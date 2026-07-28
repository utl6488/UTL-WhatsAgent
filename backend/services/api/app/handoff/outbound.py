"""AMQP publisher for agent replies.

Mirrors the ai-worker's `AmqpOutboundPublisher` shape (same exchange, routing key
`send.{company_id}`) so the Node gateway consumes both bot and agent messages
through the same code path.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import orjson


@dataclass(frozen=True, slots=True)
class AgentOutboundMessage:
    company_id: uuid.UUID
    whatsapp_account_id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    to_wa_id: str
    text: str
    correlation_id: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "company_id": str(self.company_id),
            "whatsapp_account_id": str(self.whatsapp_account_id),
            "conversation_id": str(self.conversation_id),
            "message_id": str(self.message_id),
            "to": self.to_wa_id,
            "content_type": "text",
            "text": self.text,
        }


class AgentOutboundPublisher(Protocol):
    async def publish(self, message: AgentOutboundMessage) -> None: ...


class InMemoryAgentOutbound:
    def __init__(self) -> None:
        self.messages: list[AgentOutboundMessage] = []

    async def publish(self, message: AgentOutboundMessage) -> None:
        self.messages.append(message)


class AmqpAgentOutbound:
    """Real publisher; deferred imports keep aio-pika out of test paths."""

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

    async def publish(self, message: AgentOutboundMessage) -> None:
        import aio_pika
        from utl_shared.observability import inject_trace_headers

        exchange = await self._ensure_exchange()
        headers: dict[str, Any] = {
            "company_id": str(message.company_id),
            "schema_version": "1.0.0",
            "source": "api-agent",
        }
        inject_trace_headers(headers)
        amqp_message = aio_pika.Message(
            body=orjson.dumps(message.to_payload()),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(message.message_id),
            correlation_id=message.correlation_id,
            headers=headers,
        )
        await exchange.publish(amqp_message, routing_key=f"send.{message.company_id}")


__all__ = [
    "AgentOutboundMessage",
    "AgentOutboundPublisher",
    "AmqpAgentOutbound",
    "InMemoryAgentOutbound",
]
