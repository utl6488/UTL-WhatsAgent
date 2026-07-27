"""Phase-9 LLM router, cost tracker, and budget guard.

The router uses a `client_factory` so we can wire failure per-model. Each attempt
writes an `llm_usage` row; the budget guard blocks calls once the tenant is over cap
and the pipeline surfaces the tenant's `budget_reply_when_exceeded` text.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import orjson
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from utl_shared.messaging import InMemoryReplyBus
from utl_shared.models import AiConfig, LlmUsage, Message
from utl_shared.models.enums import MessageDirection, MessageSenderType
from utl_shared.rag import FakeEmbeddingClient, FakeQdrantClient, QdrantWrapper

from app.ai import EchoLLMClient
from app.ai.llm import LLMClient, LLMMessage, LLMResult
from app.consumers.inbound_consumer import InboundConsumer
from app.graph import build_pipeline
from app.llm import BudgetExceeded, BudgetGuard, CostTracker, LLMRouter, LLMRouterError
from app.llm.cost_tracker import TokenPricing
from app.locks import ConversationLocker
from app.outbound import InMemoryOutboundPublisher


# ---- Fakes ---------------------------------------------------------------


class RecordingLLM:
    """Client that returns a canned reply and remembers every call."""

    def __init__(self, *, model: str, provider: str, prompt_tokens: int = 10, completion_tokens: int = 5) -> None:
        self._model = model
        self._provider = provider
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResult:
        self.calls.append({"model": model, "messages": messages})
        return LLMResult(
            text=f"reply-from-{self._model}",
            model=self._model,
            provider=self._provider,
            prompt_tokens=self._prompt_tokens,
            completion_tokens=self._completion_tokens,
            raw={"id": f"call-{len(self.calls)}"},
        )


class ExplodingLLM:
    """Client that always raises — used to force the router into the fallback branch."""

    def __init__(self, *, exc: BaseException | None = None) -> None:
        self._exc = exc or RuntimeError("boom")
        self.calls = 0

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResult:
        self.calls += 1
        raise self._exc


class FakeBudgetRedis:
    """Minimal Redis stand-in: `get`, `set`, `incrby`, `expire`."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> str:
        self.store[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return "OK"

    async def incrby(self, key: str, amount: int) -> int:
        current = int(self.store.get(key, "0"))
        current += amount
        self.store[key] = str(current)
        return current

    async def expire(self, key: str, seconds: int) -> int:
        if key in self.store:
            self.ttls[key] = seconds
            return 1
        return 0


# ---- Helpers -------------------------------------------------------------


async def _load_config(session_factory: async_sessionmaker, company_id: uuid.UUID) -> AiConfig:
    async with session_factory() as session:
        cfg = (
            await session.scalars(
                select(AiConfig).where(AiConfig.company_id == company_id)
            )
        ).one_or_none()
        if cfg is None:
            cfg = AiConfig(company_id=company_id)
            session.add(cfg)
            await session.commit()
    return cfg


async def _reload_config(session_factory: async_sessionmaker, config_id: uuid.UUID) -> AiConfig:
    async with session_factory() as session:
        cfg = (
            await session.scalars(select(AiConfig).where(AiConfig.id == config_id))
        ).one()
        return cfg


# ---- Cost tracker --------------------------------------------------------


async def test_cost_tracker_writes_llm_usage_row(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    tracker = CostTracker()
    result = LLMResult(
        text="ok",
        model="openai/gpt-4o-mini",
        provider="openai",
        prompt_tokens=1000,
        completion_tokens=500,
        raw={"id": "req-abc"},
    )

    async with session_factory() as session:
        row = await tracker.record(
            session,
            company_id=seeded_account["company_id"],
            result=result,
            latency_ms=123,
        )
        await session.commit()

    assert row.provider == "openai"
    assert row.model == "openai/gpt-4o-mini"
    assert row.prompt_tokens == 1000
    assert row.completion_tokens == 500
    assert row.total_tokens == 1500
    # gpt-4o-mini: 1k input * $0.00015 + 0.5k output * $0.0006 = 0.00015 + 0.0003 = $0.00045
    assert Decimal(row.cost_usd) == Decimal("0.000450")


async def test_cost_tracker_unknown_model_defaults_to_zero(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    tracker = CostTracker()
    result = LLMResult(
        text="ok",
        model="mystery/unknown-99",
        provider="mystery",
        prompt_tokens=100,
        completion_tokens=50,
        raw={},
    )
    async with session_factory() as session:
        row = await tracker.record(
            session,
            company_id=seeded_account["company_id"],
            result=result,
            latency_ms=10,
        )
        await session.commit()

    assert Decimal(row.cost_usd) == Decimal("0")


def test_token_pricing_math() -> None:
    price = TokenPricing(Decimal("0.001"), Decimal("0.002"))
    assert price.cost(1000, 500) == Decimal("0.002000")
    assert price.cost(0, 0) == Decimal("0.000000")


# ---- Budget guard --------------------------------------------------------


async def test_budget_guard_allows_when_cap_is_zero(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    guard = BudgetGuard(FakeBudgetRedis())
    async with session_factory() as session:
        await guard.check(session, company_id=seeded_account["company_id"], cap_usd=Decimal("0"))


async def test_budget_guard_hydrates_from_postgres_on_cache_miss(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    redis = FakeBudgetRedis()
    guard = BudgetGuard(redis)

    async with session_factory() as session:
        session.add(
            LlmUsage(
                company_id=seeded_account["company_id"],
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=100,
                completion_tokens=100,
                total_tokens=200,
                cost_usd=Decimal("3.50"),
                latency_ms=100,
            )
        )
        await session.commit()

    async with session_factory() as session:
        cents = await guard.spent_cents(session, seeded_account["company_id"])
    assert cents == 350
    # Redis is now primed for the next call.
    keys = list(redis.store.keys())
    assert len(keys) == 1
    assert redis.store[keys[0]] == "350"


async def test_budget_guard_raises_when_over_cap(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    redis = FakeBudgetRedis()
    guard = BudgetGuard(redis)
    async with session_factory() as session:
        session.add(
            LlmUsage(
                company_id=seeded_account["company_id"],
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                cost_usd=Decimal("11.00"),
                latency_ms=100,
            )
        )
        await session.commit()

    async with session_factory() as session:
        with pytest.raises(BudgetExceeded) as info:
            await guard.check(
                session,
                company_id=seeded_account["company_id"],
                cap_usd=Decimal("10"),
            )

    assert info.value.spent_usd == Decimal("11.00")
    assert info.value.cap_usd == Decimal("10")


async def test_budget_guard_record_bumps_counter_and_sets_ttl(
    seeded_account: dict[str, Any],
) -> None:
    redis = FakeBudgetRedis()
    guard = BudgetGuard(redis)
    await guard.record(seeded_account["company_id"], Decimal("0.55"))
    keys = list(redis.store.keys())
    assert redis.store[keys[0]] == "55"
    assert redis.ttls[keys[0]] > 0
    await guard.record(seeded_account["company_id"], Decimal("0.05"))
    assert redis.store[keys[0]] == "60"


# ---- Router --------------------------------------------------------------


async def test_router_plan_starts_with_primary_and_appends_chain(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    cfg = await _load_config(session_factory, seeded_account["company_id"])
    cfg.default_provider = "openai"
    cfg.default_model = "gpt-4o-mini"
    cfg.fallback_chain = ["anthropic/claude-3-haiku-20240307", "openai/gpt-4o-mini"]
    async with session_factory() as session:
        session.add(cfg)
        await session.commit()

    reloaded = await _reload_config(session_factory, cfg.id)
    router = LLMRouter(
        client_factory=lambda _m: RecordingLLM(model="x", provider="x"),
        cost_tracker=CostTracker(),
    )
    plan = router.plan(reloaded)
    # Primary first; duplicates from the chain deduped; order preserved.
    assert plan == ["openai/gpt-4o-mini", "anthropic/claude-3-haiku-20240307"]


async def test_router_returns_first_success(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    cfg = await _load_config(session_factory, seeded_account["company_id"])
    cfg.default_provider = "openai"
    cfg.default_model = "gpt-4o-mini"
    cfg.fallback_chain = []
    async with session_factory() as session:
        session.add(cfg)
        await session.commit()
    reloaded = await _reload_config(session_factory, cfg.id)

    recorder = RecordingLLM(model="openai/gpt-4o-mini", provider="openai")
    router = LLMRouter(client_factory=lambda _m: recorder, cost_tracker=CostTracker())

    async with session_factory() as session:
        result, attempts = await router.complete(
            session=session,
            config=reloaded,
            messages=[LLMMessage(role="user", content="hi")],
        )
        await session.commit()

    assert result.text == "reply-from-openai/gpt-4o-mini"
    assert len(attempts) == 1
    assert attempts[0].ok is True

    async with session_factory() as session:
        rows = (await session.scalars(select(LlmUsage))).all()
    assert len(rows) == 1
    assert rows[0].status == "ok"


async def test_router_falls_back_when_primary_fails(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    cfg = await _load_config(session_factory, seeded_account["company_id"])
    cfg.default_provider = "anthropic"
    cfg.default_model = "claude-3-haiku-20240307"
    cfg.fallback_chain = ["openai/gpt-4o-mini"]
    async with session_factory() as session:
        session.add(cfg)
        await session.commit()
    reloaded = await _reload_config(session_factory, cfg.id)

    exploder = ExplodingLLM()
    recorder = RecordingLLM(model="openai/gpt-4o-mini", provider="openai")

    def factory(model: str) -> LLMClient:
        return exploder if "anthropic" in model else recorder

    router = LLMRouter(client_factory=factory, cost_tracker=CostTracker())

    async with session_factory() as session:
        result, attempts = await router.complete(
            session=session,
            config=reloaded,
            messages=[LLMMessage(role="user", content="hi")],
        )
        await session.commit()

    assert result.text == "reply-from-openai/gpt-4o-mini"
    assert len(attempts) == 2
    assert attempts[0].ok is False
    assert attempts[0].error is not None
    assert attempts[1].ok is True

    async with session_factory() as session:
        rows = (await session.scalars(select(LlmUsage).order_by(LlmUsage.created_at))).all()
    # Two usage rows: the failure + the success.
    assert len(rows) == 2
    assert rows[0].status == "error"
    assert rows[1].status == "ok"


async def test_router_raises_when_every_model_fails(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    cfg = await _load_config(session_factory, seeded_account["company_id"])
    cfg.default_provider = "openai"
    cfg.default_model = "gpt-4o-mini"
    cfg.fallback_chain = ["openai/gpt-4o"]
    async with session_factory() as session:
        session.add(cfg)
        await session.commit()
    reloaded = await _reload_config(session_factory, cfg.id)

    exploder = ExplodingLLM()
    router = LLMRouter(client_factory=lambda _m: exploder, cost_tracker=CostTracker())

    async with session_factory() as session:
        with pytest.raises(LLMRouterError) as info:
            await router.complete(
                session=session,
                config=reloaded,
                messages=[LLMMessage(role="user", content="hi")],
            )
        await session.commit()

    assert len(info.value.attempts) == 2
    assert all(a.ok is False for a in info.value.attempts)


# ---- End-to-end (pipeline w/ router) ------------------------------------


@pytest.fixture
def phase9_bundle(seeded_account: dict[str, Any]) -> dict[str, Any]:  # noqa: ARG001
    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)
    publisher = InMemoryOutboundPublisher()
    bus = InMemoryReplyBus()
    redis = FakeBudgetRedis()
    llm = EchoLLMClient()
    router = LLMRouter(
        client_factory=lambda _m: llm,
        cost_tracker=CostTracker(),
        budget_guard=BudgetGuard(redis),
    )
    pipeline = build_pipeline(
        embedder=embedder,
        qdrant=qdrant,
        router=router,
        outbound_publisher=publisher,
        reply_bus=bus,
    )
    return {
        "pipeline": pipeline,
        "publisher": publisher,
        "bus": bus,
        "router": router,
        "redis": redis,
    }


async def test_pipeline_switching_provider_reflects_on_next_message(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    seeded_account: dict[str, Any],
    build_inbound_envelope: Any,
) -> None:
    """Switching default_provider between calls must route the next message differently."""

    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)
    publisher = InMemoryOutboundPublisher()

    openai_client = RecordingLLM(model="openai/gpt-4o-mini", provider="openai")
    anthropic_client = RecordingLLM(
        model="anthropic/claude-3-haiku-20240307", provider="anthropic"
    )

    def factory(model: str) -> LLMClient:
        if model.startswith("anthropic/"):
            return anthropic_client
        return openai_client

    router = LLMRouter(client_factory=factory, cost_tracker=CostTracker())
    pipeline = build_pipeline(
        embedder=embedder, qdrant=qdrant, router=router, outbound_publisher=publisher
    )
    consumer = InboundConsumer(
        session_factory=session_factory, locker=locker, pipeline=pipeline
    )

    # First message on OpenAI (default).
    envelope1 = build_inbound_envelope(text="first", wamid="w-1")
    result1 = await consumer.handle(orjson.dumps(envelope1), "corr-a")
    assert result1.reply_provider == "openai"
    assert openai_client.calls and not anthropic_client.calls

    # Flip default_provider in the DB.
    async with session_factory() as session:
        cfg = (
            await session.scalars(
                select(AiConfig).where(AiConfig.company_id == seeded_account["company_id"])
            )
        ).one()
        cfg.default_provider = "anthropic"
        cfg.default_model = "claude-3-haiku-20240307"
        await session.commit()

    envelope2 = build_inbound_envelope(text="second", wamid="w-2")
    result2 = await consumer.handle(orjson.dumps(envelope2), "corr-b")
    assert result2.reply_provider == "anthropic"
    assert len(anthropic_client.calls) == 1


async def test_pipeline_cost_rows_written_for_each_message(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    phase9_bundle: dict[str, Any],
) -> None:
    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=phase9_bundle["pipeline"],
    )
    for i in range(3):
        await consumer.handle(
            orjson.dumps(build_inbound_envelope(text=f"msg {i}", wamid=f"w{i}")),
            f"corr-{i}",
        )

    async with session_factory() as session:
        rows = (await session.scalars(select(LlmUsage))).all()
    assert len(rows) == 3
    for row in rows:
        assert row.status == "ok"
        assert row.provider == "echo"


async def test_pipeline_budget_cap_triggers_fallback_reply(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    seeded_account: dict[str, Any],
    build_inbound_envelope: Any,
) -> None:
    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)
    publisher = InMemoryOutboundPublisher()

    llm = RecordingLLM(model="openai/gpt-4o-mini", provider="openai")
    redis = FakeBudgetRedis()
    router = LLMRouter(
        client_factory=lambda _m: llm,
        cost_tracker=CostTracker(),
        budget_guard=BudgetGuard(redis),
    )
    pipeline = build_pipeline(
        embedder=embedder, qdrant=qdrant, router=router, outbound_publisher=publisher
    )
    consumer = InboundConsumer(
        session_factory=session_factory, locker=locker, pipeline=pipeline
    )

    # Seed the tenant well over-cap.
    async with session_factory() as session:
        cfg = (
            await session.scalars(
                select(AiConfig).where(AiConfig.company_id == seeded_account["company_id"])
            )
        ).one_or_none()
        if cfg is None:
            cfg = AiConfig(company_id=seeded_account["company_id"])
            session.add(cfg)
            await session.flush()
        cfg.budget_usd_month = Decimal("1.00")
        cfg.budget_reply_when_exceeded = "we're temporarily offline, sorry"
        session.add(
            LlmUsage(
                company_id=seeded_account["company_id"],
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                cost_usd=Decimal("5.00"),
                latency_ms=1,
            )
        )
        await session.commit()

    envelope = build_inbound_envelope(text="hi", wamid="cap-1")
    result = await consumer.handle(orjson.dumps(envelope), "corr-cap")

    # No LLM was called — router raised BudgetExceeded before dispatch.
    assert llm.calls == []
    # The fallback reply reached the customer via publish_outbound.
    assert result.reply_text == "we're temporarily offline, sorry"
    assert result.outbound_published is True
    assert result.reply_provider == "system"
    async with session_factory() as session:
        assistant = (
            await session.scalars(
                select(Message).where(
                    Message.direction == MessageDirection.OUTBOUND,
                    Message.sender_type == MessageSenderType.BOT,
                )
            )
        ).all()
    assert len(assistant) == 1
    assert assistant[0].text == "we're temporarily offline, sorry"
    assert publisher.messages[0].text == "we're temporarily offline, sorry"
