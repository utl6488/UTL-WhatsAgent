"""Production entrypoint: wire AMQP + Redis + DB, then start the consumer loops."""

from __future__ import annotations

import asyncio
import signal

import aio_pika
import redis.asyncio as redis_async
from aio_pika.abc import AbstractIncomingMessage
from utl_shared.db.engine import build_session_factory, get_engine
from utl_shared.observability import bind_context, configure_logging, get_logger

from app.consumers import InboundConsumer, StatusConsumer
from app.locks import ConversationLocker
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


async def _run(settings: WorkerSettings) -> None:
    engine = get_engine()
    session_factory = build_session_factory(engine)

    redis_client = redis_async.from_url(settings.datastores.redis_url, decode_responses=True)
    # `redis.Redis.set` returns a wider signature than our `RedisLike` protocol demands
    # (extra kwargs like `ex`, `xx`, `keepttl`); the subset the locker uses is
    # signature-compatible. Cast rather than widen the protocol so tests keep their
    # minimal FakeRedis.
    from typing import cast

    from app.locks import RedisLike

    locker = ConversationLocker(
        cast(RedisLike, redis_client),
        ttl_seconds=settings.conversation_lock_ttl_seconds,
        wait_ms=settings.conversation_lock_wait_ms,
        max_wait_ms=settings.conversation_lock_max_wait_ms,
    )
    inbound = InboundConsumer(session_factory=session_factory, locker=locker)
    status = StatusConsumer(session_factory=session_factory)

    connection = await aio_pika.connect_robust(settings.datastores.rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=settings.worker_prefetch)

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
