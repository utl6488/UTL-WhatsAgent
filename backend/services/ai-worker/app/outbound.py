"""AMQP publisher for outbound assistant messages.

Publishes to the `whatsapp.outbound` exchange with routing key `send.{company_id}`,
consumed by the Node.js gateway which posts to the Meta Graph API. Mirrors the shape
of `AmqpKbIngestPublisher` — one channel per publisher, lazy exchange declare.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import orjson


@dataclass(frozen=True, slots=True)
class OutboundMessage:
    """One outbound WhatsApp send command.

    `channel_type` picks which gateway consumes the message:
    * `cloud_api` (default) → routing key `send.{company_id}` → Cloud API gateway
    * `qr_web`               → routing key `send.qr.{company_id}` → QR gateway
    """

    company_id: uuid.UUID
    whatsapp_account_id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    to_wa_id: str
    content_type: str
    text: str | None
    correlation_id: str
    channel_type: str = "cloud_api"

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "company_id": str(self.company_id),
            "whatsapp_account_id": str(self.whatsapp_account_id),
            "conversation_id": str(self.conversation_id),
            "message_id": str(self.message_id),
            "to": self.to_wa_id,
            "content_type": self.content_type,
            "text": self.text,
            "channel_type": self.channel_type,
        }

    def routing_key(self) -> str:
        if self.channel_type == "qr_web":
            return f"send.qr.{self.company_id}"
        return f"send.{self.company_id}"


class OutboundPublisher(Protocol):
    async def publish(self, message: OutboundMessage) -> None: ...


class InMemoryOutboundPublisher:
    """Records every publish. Tests assert against `.messages`."""

    def __init__(self) -> None:
        self.messages: list[OutboundMessage] = []

    async def publish(self, message: OutboundMessage) -> None:
        self.messages.append(message)


class AmqpOutboundPublisher:
    """Production publisher over an aio-pika channel."""

    def __init__(self, channel: Any, exchange_name: str = "whatsapp.outbound") -> None:
        self._channel = channel
        self._exchange_name = exchange_name
        self._exchange: Any | None = None

    async def _ensure_exchange(self) -> Any:
        if self._exchange is not None:
            return self._exchange
        import aio_pika

        self._exchange = await self._channel.declare_exchange(
            self._exchange_name, aio_pika.ExchangeType.TOPIC, durable=True
        )
        return self._exchange

    async def publish(self, message: OutboundMessage) -> None:
        import aio_pika
        from utl_shared.observability import inject_trace_headers

        exchange = await self._ensure_exchange()
        body = orjson.dumps(message.to_payload())
        headers: dict[str, Any] = {
            "company_id": str(message.company_id),
            "schema_version": "1.0.0",
            "source": "ai-worker",
        }
        inject_trace_headers(headers)
        amqp_message = aio_pika.Message(
            body=body,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(message.message_id),
            correlation_id=message.correlation_id,
            headers=headers,
        )
        await exchange.publish(amqp_message, routing_key=message.routing_key())


__all__ = [
    "AmqpOutboundPublisher",
    "InMemoryOutboundPublisher",
    "OutboundMessage",
    "OutboundPublisher",
]
