"""AMQP publisher for kb.ingest jobs.

Two implementations:

* `AmqpKbIngestPublisher` — production wrapper over aio-pika; publishes to the
  `kb.ingest` direct exchange with a durable, persistent message per document.
* `InMemoryKbIngestPublisher` — records every publish for tests / dev fallback so
  the API can run without RabbitMQ.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import orjson


@dataclass(frozen=True, slots=True)
class KbIngestJob:
    company_id: uuid.UUID
    document_id: uuid.UUID
    object_key: str
    source_type: str
    source_uri: str | None
    mime_type: str | None
    correlation_id: str


class KbIngestPublisher(Protocol):
    async def publish(self, job: KbIngestJob) -> None: ...


class InMemoryKbIngestPublisher:
    def __init__(self) -> None:
        self.jobs: list[KbIngestJob] = []

    async def publish(self, job: KbIngestJob) -> None:
        self.jobs.append(job)


class AmqpKbIngestPublisher:
    """Real AMQP wrapper. Constructed at app startup with a live channel."""

    def __init__(self, channel: Any, exchange_name: str = "kb.ingest") -> None:
        self._channel = channel
        self._exchange_name = exchange_name
        self._exchange: Any | None = None

    async def _ensure_exchange(self) -> Any:
        if self._exchange is not None:
            return self._exchange
        import aio_pika

        self._exchange = await self._channel.declare_exchange(
            self._exchange_name, aio_pika.ExchangeType.DIRECT, durable=True
        )
        return self._exchange

    async def publish(self, job: KbIngestJob) -> None:
        import aio_pika
        from utl_shared.observability import inject_trace_headers

        exchange = await self._ensure_exchange()
        payload = {
            "company_id": str(job.company_id),
            "document_id": str(job.document_id),
            "object_key": job.object_key,
            "source_type": job.source_type,
            "source_uri": job.source_uri,
            "mime_type": job.mime_type,
        }
        headers: dict[str, Any] = {
            "company_id": str(job.company_id),
            "schema_version": "1.0.0",
            "source": "kb.upload",
        }
        # W3C traceparent + tracestate go on the same dict — Phase 13.
        inject_trace_headers(headers)
        message = aio_pika.Message(
            body=orjson.dumps(payload),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            correlation_id=job.correlation_id,
            headers=headers,
        )
        await exchange.publish(message, routing_key="ingest")


__all__ = [
    "AmqpKbIngestPublisher",
    "InMemoryKbIngestPublisher",
    "KbIngestJob",
    "KbIngestPublisher",
]
