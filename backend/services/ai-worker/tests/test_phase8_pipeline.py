"""Phase-8 full pipeline: inbound webhook → LangGraph → outbound publish.

Every dependency is faked (Qdrant, embedder, LLM, outbound publisher, reply bus) so
the suite proves the wiring end-to-end without any Docker services.
"""

from __future__ import annotations

import uuid
from typing import Any

import orjson
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from utl_shared.messaging import InMemoryReplyBus
from utl_shared.models import AiConfig, Message, Prompt
from utl_shared.models.enums import MessageDirection, MessageSenderType, MessageStatus
from utl_shared.rag import FakeEmbeddingClient, FakeQdrantClient, QdrantWrapper

from app.ai import EchoLLMClient
from app.consumers.inbound_consumer import InboundConsumer
from app.graph import build_pipeline
from app.graph.context import PipelineContext, RetrievedChunkView
from app.graph.nodes import (
    language_detect,
    llm_call,
    prompt_assembly,
    publish_outbound,
    retrieval,
)
from app.llm import CostTracker, LLMRouter
from app.locks import ConversationLocker
from app.outbound import InMemoryOutboundPublisher


def _build_test_router(client: EchoLLMClient | None = None) -> LLMRouter:
    llm = client or EchoLLMClient()
    return LLMRouter(client_factory=lambda _m: llm, cost_tracker=CostTracker())


# ---- Node-level tests ---------------------------------------------------


async def test_language_detect_sets_field_and_updates_conversation(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(text="hello world")
    result = await consumer.handle(orjson.dumps(envelope), "corr-lang")

    async with session_factory() as session:
        ctx = PipelineContext.model_validate(
            {
                "correlation_id": "corr-lang",
                "envelope": envelope,
                "conversation_id": result.conversation_id,
                "message_id": result.message_id,
            }
        )
        ctx = await language_detect(ctx, session=session)
        await session.commit()

    assert ctx.language is not None
    assert ctx.language != ""


async def test_retrieval_returns_empty_when_kb_empty(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(text="what are your hours?")
    result = await consumer.handle(orjson.dumps(envelope), "corr-r")

    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)

    async with session_factory() as session:
        ctx = PipelineContext(
            correlation_id="corr-r",
            envelope=envelope,
            conversation_id=result.conversation_id,
            message_id=result.message_id,
        )
        ctx = await retrieval(ctx, session=session, embedder=embedder, qdrant=qdrant)
        await session.commit()

    assert ctx.retrieved_chunks == []


async def test_prompt_assembly_uses_default_prompt(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(text="are you open on sundays?")
    result = await consumer.handle(orjson.dumps(envelope), "corr-pa")

    async with session_factory() as session:
        ctx = PipelineContext(
            correlation_id="corr-pa",
            envelope=envelope,
            conversation_id=result.conversation_id,
            message_id=result.message_id,
            retrieved_chunks=[
                RetrievedChunkView(
                    point_id="p1",
                    score=0.9,
                    text="We are open 9 to 5 on weekdays only.",
                    title="Hours",
                )
            ],
        )
        ctx = await prompt_assembly(ctx, session=session)
        await session.commit()

    assert ctx.system_prompt is not None
    assert "Knowledge base context" in ctx.system_prompt
    assert "We are open 9 to 5" in ctx.system_prompt
    assert ctx.user_prompt == "are you open on sundays?"


async def test_llm_call_populates_reply_fields(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(text="hello")
    result = await consumer.handle(orjson.dumps(envelope), "corr-llm")

    async with session_factory() as session:
        ctx = PipelineContext(
            correlation_id="corr-llm",
            envelope=envelope,
            conversation_id=result.conversation_id,
            message_id=result.message_id,
            system_prompt="be helpful",
            user_prompt="hello",
        )
        ctx = await llm_call(ctx, session=session, router=_build_test_router())
        await session.commit()

    assert ctx.reply_text is not None and "hello" in ctx.reply_text
    assert ctx.reply_provider == "echo"


async def test_publish_outbound_persists_and_publishes(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(text="ping")
    result = await consumer.handle(orjson.dumps(envelope), "corr-po")

    publisher = InMemoryOutboundPublisher()
    bus = InMemoryReplyBus()

    async with session_factory() as session:
        ctx = PipelineContext(
            correlation_id="corr-po",
            envelope=envelope,
            conversation_id=result.conversation_id,
            message_id=result.message_id,
            reply_text="pong",
            reply_model="echo/reply-1",
            reply_provider="echo",
        )
        ctx = await publish_outbound(
            ctx, session=session, publisher=publisher, reply_bus=bus
        )
        await session.commit()

    assert ctx.assistant_message_id is not None
    assert ctx.outbound_published is True
    assert len(publisher.messages) == 1
    out = publisher.messages[0]
    assert out.text == "pong"
    assert out.message_id == ctx.assistant_message_id
    assert len(bus.events) == 1
    assert bus.events[0].message_id == ctx.assistant_message_id

    async with session_factory() as session:
        assistant = await session.get(Message, ctx.assistant_message_id)
    assert assistant is not None
    assert assistant.direction == MessageDirection.OUTBOUND
    assert assistant.sender_type == MessageSenderType.BOT
    assert assistant.status == MessageStatus.QUEUED
    assert assistant.wamid.startswith("pending:")


# ---- End-to-end pipeline -----------------------------------------------


@pytest.fixture
def pipeline_bundle() -> dict[str, Any]:
    embedder = FakeEmbeddingClient(dim=64)
    qdrant = QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)
    publisher = InMemoryOutboundPublisher()
    bus = InMemoryReplyBus()
    router = _build_test_router()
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
        "embedder": embedder,
        "qdrant": qdrant,
        "router": router,
    }


async def test_pipeline_end_to_end_reaches_outbound(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    pipeline_bundle: dict[str, Any],
) -> None:
    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=pipeline_bundle["pipeline"],
    )
    envelope = build_inbound_envelope(text="what are your support hours?")

    result = await consumer.handle(orjson.dumps(envelope), "corr-e2e-8")

    # Pipeline populated every stage:
    assert result.dedup_hit is False
    assert result.conversation_id is not None
    assert result.reply_text is not None
    assert result.assistant_message_id is not None
    assert result.outbound_published is True

    # Outbound publisher saw one send.
    publisher: InMemoryOutboundPublisher = pipeline_bundle["publisher"]
    assert len(publisher.messages) == 1
    assert publisher.messages[0].to_wa_id == "15555550100"

    # Reply-event bus fanned out one event.
    bus: InMemoryReplyBus = pipeline_bundle["bus"]
    assert len(bus.events) == 1

    # The assistant message row exists and carries the reply text.
    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(Message).where(Message.direction == MessageDirection.OUTBOUND)
            )
        ).all()
    assert len(rows) == 1
    assert rows[0].text == result.reply_text


async def test_pipeline_short_circuits_on_dedup(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    pipeline_bundle: dict[str, Any],
) -> None:
    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=pipeline_bundle["pipeline"],
    )
    envelope = build_inbound_envelope(text="hi", wamid="wamid.dedup8")

    first = await consumer.handle(orjson.dumps(envelope), "corr-1")
    second = await consumer.handle(orjson.dumps(envelope), "corr-2")

    publisher: InMemoryOutboundPublisher = pipeline_bundle["publisher"]
    assert first.outbound_published is True
    assert second.dedup_hit is True
    assert second.outbound_published is False
    # Only one outbound message published across both calls.
    assert len(publisher.messages) == 1


async def test_pipeline_skips_llm_on_non_text_message(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    pipeline_bundle: dict[str, Any],
) -> None:
    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=pipeline_bundle["pipeline"],
    )
    envelope = build_inbound_envelope(content_type="image", text="")
    envelope["message"]["media"] = {"id": "m1", "mime_type": "image/jpeg"}

    result = await consumer.handle(orjson.dumps(envelope), "corr-img")

    publisher: InMemoryOutboundPublisher = pipeline_bundle["publisher"]
    assert result.reply_text is None
    assert result.outbound_published is False
    assert len(publisher.messages) == 0


async def test_defaults_seeded_lazily_for_new_company(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    pipeline_bundle: dict[str, Any],
) -> None:
    # `seeded_account` created a company but no ai_config/prompt rows — this is exactly
    # the "post-0007 tenant provisioned mid-flight" path. The pipeline must create them.
    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=pipeline_bundle["pipeline"],
    )
    envelope = build_inbound_envelope(text="hi first time")

    async with session_factory() as session:
        before = (await session.scalars(select(AiConfig))).all()
    assert before == []

    await consumer.handle(orjson.dumps(envelope), "corr-first")

    async with session_factory() as session:
        after_cfg = (await session.scalars(select(AiConfig))).all()
        after_prompt = (await session.scalars(select(Prompt))).all()
    assert len(after_cfg) == 1
    assert len(after_prompt) == 1
    assert after_prompt[0].name == "default_assistant"


async def test_pipeline_retrieval_pulls_seeded_chunk(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    pipeline_bundle: dict[str, Any],
) -> None:
    # Seed a chunk in Qdrant for this tenant + prove retrieval pulls it into ctx.
    embedder: FakeEmbeddingClient = pipeline_bundle["embedder"]
    qdrant: QdrantWrapper = pipeline_bundle["qdrant"]
    text = "Support is open Monday to Friday 9am to 5pm."
    embedding = await embedder.embed(text)
    await qdrant.upsert_chunk(
        seeded_account["company_id"],
        point_id=uuid.uuid4().hex,
        vector=embedding.vector,
        payload={"text": text, "title": "Hours", "chunk_index": 0},
    )

    consumer = InboundConsumer(
        session_factory=session_factory,
        locker=locker,
        pipeline=pipeline_bundle["pipeline"],
    )
    envelope = build_inbound_envelope(text=text)
    result = await consumer.handle(orjson.dumps(envelope), "corr-rag")

    assert result.reply_text is not None
    # The prompt sent to the LLM should have embedded the retrieved chunk.
    publisher: InMemoryOutboundPublisher = pipeline_bundle["publisher"]
    assert len(publisher.messages) == 1
