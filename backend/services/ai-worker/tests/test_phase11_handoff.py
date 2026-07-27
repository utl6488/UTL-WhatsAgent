"""Phase-11 confidence + handoff + presence + assigner.

Covers:
* Confidence heuristic — refusal phrases lower the score below the threshold.
* AgentPresence — heartbeat, stale sweep, active().
* RoundRobinAssigner — least-recently-assigned wins, stamps updated.
* Full pipeline — forcing low confidence flips the conversation to `handoff_pending`,
  assigns an online agent, and emits a `handoff` ConversationEvent.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import orjson
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from utl_shared.messaging import InMemoryReplyBus
from utl_shared.models import AiConfig, Conversation
from utl_shared.models.enums import ConversationStatus
from utl_shared.rag import FakeEmbeddingClient, FakeQdrantClient, QdrantWrapper

from app.ai import EchoLLMClient
from app.ai.llm import LLMMessage, LLMResult
from app.consumers.inbound_consumer import InboundConsumer
from app.graph import build_pipeline
from app.graph.nodes.confidence import score_reply
from app.handoff import AgentPresence, NoAgentAvailableError, RoundRobinAssigner
from app.llm import CostTracker, LLMRouter
from app.locks import ConversationLocker
from app.outbound import InMemoryOutboundPublisher


# ---- Confidence heuristic ------------------------------------------------


def test_score_reply_penalises_refusal_phrases() -> None:
    high = score_reply(
        reply_text="Sure — our support hours are 9am to 5pm Monday to Friday.",
        retrieved_chunks=1,
    )
    low = score_reply(
        reply_text="I don't know the answer to that; please contact support.",
        retrieved_chunks=1,
    )
    assert high >= 0.9
    assert low < 0.4


def test_score_reply_empty_reply_is_zero() -> None:
    assert score_reply(reply_text=None, retrieved_chunks=0) == 0.0
    assert score_reply(reply_text="   ", retrieved_chunks=0) == 0.0


# ---- Presence ------------------------------------------------------------


class FakePresenceRedis:
    """Minimal Redis sorted-set stand-in for AgentPresence + RoundRobinAssigner."""

    def __init__(self) -> None:
        self.sets: dict[str, dict[str, float]] = {}
        self.ttls: dict[str, int] = {}

    async def zadd(self, name: str, mapping: dict[str, float]) -> int:
        bucket = self.sets.setdefault(name, {})
        added = 0
        for member, score in mapping.items():
            if member not in bucket:
                added += 1
            bucket[member] = score
        return added

    async def zrem(self, name: str, *values: str) -> int:
        bucket = self.sets.get(name, {})
        removed = 0
        for v in values:
            if v in bucket:
                del bucket[v]
                removed += 1
        return removed

    async def zrangebyscore(
        self,
        name: str,
        min: float,
        max: float,
        start: int | None = None,  # noqa: ARG002
        num: int | None = None,  # noqa: ARG002
        withscores: bool = False,  # noqa: ARG002
    ) -> list[str]:
        return [m for m, s in self.sets.get(name, {}).items() if min <= s <= max]

    async def zremrangebyscore(self, name: str, min: float, max: float) -> int:
        bucket = self.sets.get(name, {})
        stale = [m for m, s in bucket.items() if min <= s <= max]
        for m in stale:
            del bucket[m]
        return len(stale)

    async def zscore(self, name: str, value: str) -> float | None:
        return self.sets.get(name, {}).get(value)

    async def expire(self, key: str, seconds: int) -> int:
        if key in self.sets:
            self.ttls[key] = seconds
            return 1
        return 0


async def test_presence_heartbeat_and_active() -> None:
    redis = FakePresenceRedis()
    presence = AgentPresence(redis, stale_after_seconds=60)
    company_id = uuid.uuid4()
    a1 = uuid.uuid4()
    a2 = uuid.uuid4()

    await presence.heartbeat(company_id, a1, now=1000.0)
    await presence.heartbeat(company_id, a2, now=1000.0)
    active = await presence.active(company_id, now=1000.0)
    assert set(active) == {a1, a2}

    # a1 stale after threshold; a2 fresh.
    active_later = await presence.active(company_id, now=1000.0 + 30)  # both still fresh
    assert set(active_later) == {a1, a2}

    await presence.heartbeat(company_id, a2, now=1000.0 + 120)
    active_much_later = await presence.active(company_id, now=1000.0 + 130)
    # a1 last-seen was 1000, cutoff = 1130-60 = 1070; 1000 < 1070 → stale.
    assert set(active_much_later) == {a2}


async def test_presence_disconnect_removes_agent() -> None:
    redis = FakePresenceRedis()
    presence = AgentPresence(redis)
    company_id = uuid.uuid4()
    a1 = uuid.uuid4()
    await presence.heartbeat(company_id, a1)
    await presence.disconnect(company_id, a1)
    assert await presence.active(company_id) == []


# ---- Round-robin assigner ------------------------------------------------


async def test_assigner_picks_least_recently_assigned() -> None:
    redis = FakePresenceRedis()
    assigner = RoundRobinAssigner(redis)
    company_id = uuid.uuid4()
    a1 = uuid.uuid4()
    a2 = uuid.uuid4()
    a3 = uuid.uuid4()

    # First assignment: all agents at score 0, tie-breaks by uuid.
    first = await assigner.assign(company_id, [a1, a2, a3], now=1000.0)
    # Second: `first` now has a fresh score; other two still 0 (tie).
    second = await assigner.assign(company_id, [a1, a2, a3], now=1001.0)
    assert second != first
    third = await assigner.assign(company_id, [a1, a2, a3], now=1002.0)
    # After 3 rounds, all three should have been chosen exactly once.
    assert {first, second, third} == {a1, a2, a3}


async def test_assigner_raises_when_no_candidates() -> None:
    redis = FakePresenceRedis()
    assigner = RoundRobinAssigner(redis)
    with pytest.raises(NoAgentAvailableError):
        await assigner.assign(uuid.uuid4(), [])


# ---- End-to-end pipeline: forced low-confidence handoff -----------------


class LowConfidenceLLM:
    """Client that always returns a refusal-flavoured reply — forces handoff."""

    def __init__(self) -> None:
        self.calls = 0

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        temperature: float,  # noqa: ARG002
        max_tokens: int,  # noqa: ARG002
    ) -> LLMResult:
        self.calls += 1
        return LLMResult(
            text="I don't know the answer; please contact support.",
            model=model,
            provider=model.split("/", 1)[0] if "/" in model else "openai",
            prompt_tokens=5,
            completion_tokens=8,
            raw={"id": f"call-{self.calls}"},
        )


@pytest.fixture
def handoff_bundle(seeded_account: dict[str, Any]) -> dict[str, Any]:  # noqa: ARG001
    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)
    publisher = InMemoryOutboundPublisher()
    bus = InMemoryReplyBus()
    llm = LowConfidenceLLM()
    router = LLMRouter(client_factory=lambda _m: llm, cost_tracker=CostTracker())
    redis = FakePresenceRedis()
    presence = AgentPresence(redis, stale_after_seconds=300)
    assigner = RoundRobinAssigner(redis)
    pipeline = build_pipeline(
        embedder=embedder,
        qdrant=qdrant,
        router=router,
        outbound_publisher=publisher,
        reply_bus=bus,
        presence=presence,
        assigner=assigner,
    )
    return {
        "pipeline": pipeline,
        "publisher": publisher,
        "bus": bus,
        "llm": llm,
        "presence": presence,
        "assigner": assigner,
    }


async def test_pipeline_low_confidence_flips_status_and_notifies(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    seeded_account: dict[str, Any],
    handoff_bundle: dict[str, Any],
) -> None:
    # One online agent — round-robin picks them.
    agent_id = uuid.uuid4()
    await handoff_bundle["presence"].heartbeat(seeded_account["company_id"], agent_id)

    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=handoff_bundle["pipeline"],
    )
    result = await consumer.handle(
        orjson.dumps(build_inbound_envelope(text="what is your refund policy?", wamid="w-hd1")),
        "corr-hd",
    )

    assert result.confidence_score is not None and result.confidence_score < 0.4
    assert result.handoff_triggered is True
    assert result.handoff_assigned_agent_id == agent_id
    assert result.reply_text is not None
    # Customer sees the polite handoff text, not the low-confidence bot reply.
    assert "connect you" in result.reply_text.lower()

    # Conversation row flipped to handoff_pending with the agent assigned.
    async with session_factory() as session:
        conv = await session.get(Conversation, result.conversation_id)
    assert conv is not None
    assert conv.status == ConversationStatus.HANDOFF_PENDING
    assert conv.assigned_agent_id == agent_id

    # `handoff` event + `reply` event both fired on the bus.
    bus: InMemoryReplyBus = handoff_bundle["bus"]
    event_types = [e.type for e in bus.events]
    assert "handoff" in event_types
    assert "reply" in event_types

    handoff_event = next(e for e in bus.events if e.type == "handoff")
    assert handoff_event.assigned_agent_id == agent_id
    assert handoff_event.status == "handoff_pending"


async def test_pipeline_no_handoff_when_confidence_high(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    seeded_account: dict[str, Any],  # noqa: ARG001
) -> None:
    """The default Echo client returns a confident-looking reply — no handoff fires."""

    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)
    publisher = InMemoryOutboundPublisher()
    bus = InMemoryReplyBus()
    router = LLMRouter(client_factory=lambda _m: EchoLLMClient(), cost_tracker=CostTracker())
    redis = FakePresenceRedis()
    presence = AgentPresence(redis)
    assigner = RoundRobinAssigner(redis)
    pipeline = build_pipeline(
        embedder=embedder,
        qdrant=qdrant,
        router=router,
        outbound_publisher=publisher,
        reply_bus=bus,
        presence=presence,
        assigner=assigner,
    )
    consumer = InboundConsumer(
        session_factory=session_factory, locker=locker, pipeline=pipeline
    )

    result = await consumer.handle(
        orjson.dumps(build_inbound_envelope(text="what is your address?", wamid="w-conf")),
        "corr-conf",
    )
    assert result.handoff_triggered is False
    assert result.confidence_score is not None
    assert result.confidence_score > 0.4


async def test_pipeline_low_confidence_without_online_agents_still_flips_status(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    seeded_account: dict[str, Any],  # noqa: ARG001
    handoff_bundle: dict[str, Any],
) -> None:
    """No online agent → assigned_agent_id stays NULL but status still flips."""

    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=handoff_bundle["pipeline"],
    )
    result = await consumer.handle(
        orjson.dumps(build_inbound_envelope(text="what's your policy?", wamid="w-noagent")),
        "corr-noagent",
    )
    assert result.handoff_triggered is True
    assert result.handoff_assigned_agent_id is None

    async with session_factory() as session:
        conv = await session.get(Conversation, result.conversation_id)
    assert conv is not None
    assert conv.status == ConversationStatus.HANDOFF_PENDING
    assert conv.assigned_agent_id is None


async def test_pipeline_handoff_disabled_lets_low_confidence_reply_through(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    seeded_account: dict[str, Any],
    handoff_bundle: dict[str, Any],
) -> None:
    """If handoff_enabled=False the low-confidence bot reply reaches the customer as-is."""

    # Pre-seed the AiConfig with handoff disabled.
    async with session_factory() as session:
        cfg = AiConfig(
            company_id=seeded_account["company_id"],
            handoff_enabled=False,
        )
        session.add(cfg)
        await session.commit()

    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=handoff_bundle["pipeline"],
    )
    result = await consumer.handle(
        orjson.dumps(build_inbound_envelope(text="q", wamid="w-off")),
        "corr-off",
    )

    assert result.handoff_triggered is False
    assert result.reply_text is not None
    # The raw low-confidence bot reply is what the customer sees.
    assert "don't know" in result.reply_text.lower()

    async with session_factory() as session:
        conv = await session.get(Conversation, result.conversation_id)
    assert conv is not None
    assert conv.status == ConversationStatus.BOT
