"""Production entrypoint: wire AMQP + Redis + DB + LLM, then start the consumer loops."""

from __future__ import annotations

import asyncio
import signal
from typing import Any, cast

import aio_pika
import redis.asyncio as redis_async
from aio_pika.abc import AbstractIncomingMessage
from utl_shared.db.engine import build_session_factory, get_engine
from utl_shared.messaging import RedisReplyBus
from utl_shared.observability import bind_context, configure_logging, get_logger
from utl_shared.rag import FakeQdrantClient, QdrantClientProtocol, QdrantWrapper

from app.ai import EchoLLMClient, LiteLLMClient, LLMClient
from app.cache import SemanticCache
from app.consumers import InboundConsumer, StatusConsumer
from app.graph import build_pipeline
from app.handoff import AgentPresence, RoundRobinAssigner
from app.handoff.assigner import AssignerRedis
from app.handoff.presence import PresenceRedis
from app.llm import BudgetGuard, CostTracker, LLMRouter
from app.locks import ConversationLocker, RedisLike
from app.memory import LongTermSummarizer, ShortTermMemory
from app.outbound import AmqpOutboundPublisher
from app.settings import WorkerSettings, get_worker_settings

_log = get_logger(__name__)


async def _consume_inbound(message: AbstractIncomingMessage, consumer: InboundConsumer) -> None:
    correlation_id = message.correlation_id or (message.message_id or "-")
    bind_context(correlation_id=correlation_id)
    try:
        await consumer.handle(message.body, correlation_id)
        await message.ack()
    except Exception as exc:
        _log.exception("inbound.failed", err=str(exc))
        await message.nack(requeue=False)


async def _consume_status(message: AbstractIncomingMessage, consumer: StatusConsumer) -> None:
    correlation_id = message.correlation_id or (message.message_id or "-")
    bind_context(correlation_id=correlation_id)
    try:
        await consumer.handle(message.body, correlation_id)
        await message.ack()
    except Exception as exc:
        _log.exception("status.failed", err=str(exc))
        await message.nack(requeue=False)


def _build_llm_client(settings: WorkerSettings) -> LLMClient:
    if settings.llm_provider == "echo":
        return EchoLLMClient()
    return LiteLLMClient(api_base=settings.litellm_api_base)


def _build_router(settings: WorkerSettings, redis_client: Any) -> LLMRouter:
    """Same client for every model in prod (LiteLLM routes by model name); Echo in dev."""

    client = _build_llm_client(settings)
    factory = lambda _model: client  # noqa: E731 — one-liner is clearer than a def
    guard = BudgetGuard(redis_client)
    return LLMRouter(client_factory=factory, cost_tracker=CostTracker(), budget_guard=guard)


def _build_qdrant(settings: WorkerSettings) -> QdrantWrapper:
    # Real client wiring lands in Phase 13 alongside the full observability rollout —
    # the fake keeps the pipeline runnable end-to-end without a Qdrant container.
    if settings.shared.app_env.value in {"local", "test"}:
        return QdrantWrapper(FakeQdrantClient(), vector_size=settings.embedding_dims)
    from qdrant_client import AsyncQdrantClient

    api_key = (
        settings.datastores.qdrant_api_key.get_secret_value()
        if settings.datastores.qdrant_api_key is not None
        else None
    )
    client = AsyncQdrantClient(url=settings.datastores.qdrant_url, api_key=api_key)
    return QdrantWrapper(cast(QdrantClientProtocol, client), vector_size=settings.embedding_dims)


async def _run(settings: WorkerSettings) -> None:
    engine = get_engine()
    session_factory = build_session_factory(engine)

    redis_client = redis_async.from_url(settings.datastores.redis_url, decode_responses=True)
    locker = ConversationLocker(
        cast(RedisLike, redis_client),
        ttl_seconds=settings.conversation_lock_ttl_seconds,
        wait_ms=settings.conversation_lock_wait_ms,
        max_wait_ms=settings.conversation_lock_max_wait_ms,
    )

    # Embedding: Phase 7 wired the FakeEmbeddingClient into the KB path; the LLM router
    # (Phase 9) replaces this with the real LiteLLM embedder. For Phase 8 the fake is
    # sufficient — same client the KB ingest test path uses, so search is consistent.
    from utl_shared.rag import FakeEmbeddingClient

    embedder = FakeEmbeddingClient(dim=settings.embedding_dims)
    qdrant = _build_qdrant(settings)
    router = _build_router(settings, redis_client)

    # Phase 10 wiring — semantic cache + memory + summarizer share the same Redis
    # connection as the ordering lock / reply bus / budget guard.
    semantic_cache = SemanticCache(redis=redis_client, qdrant=qdrant, embedder=embedder)
    short_term = ShortTermMemory(redis_client)
    summarizer = LongTermSummarizer(router)

    # Phase 11 — human handoff plumbing (agents subscribe via SSE; API endpoint below
    # heartbeats them into the presence tracker). The real Redis client exposes a
    # wider zadd signature than our Protocols require — cast so mypy sees the subset
    # the code actually calls.
    presence = AgentPresence(cast(PresenceRedis, redis_client))
    assigner = RoundRobinAssigner(cast(AssignerRedis, redis_client))

    connection = await aio_pika.connect_robust(settings.datastores.rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=settings.worker_prefetch)

    # Outbound publisher shares the channel; declares its exchange on first publish.
    outbound_publisher = AmqpOutboundPublisher(channel, exchange_name=settings.outbound_exchange)

    reply_bus = RedisReplyBus(redis_client)

    pipeline = build_pipeline(
        embedder=embedder,
        qdrant=qdrant,
        router=router,
        outbound_publisher=outbound_publisher,
        reply_bus=reply_bus,
        semantic_cache=semantic_cache,
        short_term=short_term,
        summarizer=summarizer,
        presence=presence,
        assigner=assigner,
    )

    inbound = InboundConsumer(session_factory=session_factory, locker=locker, pipeline=pipeline)
    status = StatusConsumer(session_factory=session_factory)

    inbound_exchange = await channel.declare_exchange(
        settings.inbound_exchange, aio_pika.ExchangeType.TOPIC, durable=True
    )
    inbound_queue = await channel.declare_queue(settings.inbound_queue, durable=True)
    await inbound_queue.bind(inbound_exchange, routing_key="message.*.*")

    status_queue = await channel.declare_queue(settings.status_queue, durable=True)
    await status_queue.bind(inbound_exchange, routing_key="status.*")

    stop_event = asyncio.Event()

    def _shutdown(_signum: int, _frame: object) -> None:
        _log.info("worker.shutdown_signal")
        stop_event.set()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    await inbound_queue.consume(lambda msg: _consume_inbound(msg, inbound))
    await status_queue.consume(lambda msg: _consume_status(msg, status))

    _log.info(
        "worker.ready",
        prefetch=settings.worker_prefetch,
        inbound_queue=settings.inbound_queue,
        status_queue=settings.status_queue,
        llm_provider=settings.llm_provider,
    )

    await stop_event.wait()

    await channel.close()
    await connection.close()
    await redis_client.close()
    await engine.dispose()


def main() -> None:
    settings = get_worker_settings()
    configure_logging(service_name=settings.shared.service_name, level=settings.shared.log_level)
    _log.info("worker.starting", env=settings.shared.app_env.value)
    asyncio.run(_run(settings))


if __name__ == "__main__":
    main()
