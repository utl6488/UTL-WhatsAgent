"""Realtime pub/sub bus for AI-worker → api conversation events.

Phase 8 shipped this as a reply-only stub; Phase 11 broadens it to a general
`ConversationEvent` carrier with a `type` discriminator, while keeping the original
`ReplyEvent` shape as the default `type="reply"` payload for backwards compatibility.

Event types:
* `reply`         — assistant/bot message the ai-worker just produced.
* `agent_reply`   — human agent posted a message via the api.
* `handoff`       — bot flipped conversation to `handoff_pending`, optionally with
                    an assigned agent id.
* `status_change` — conversation status transition (bot ↔ human ↔ closed).

Two implementations:
* `RedisReplyBus`   — production, uses Redis pub/sub. Channel name is `reply:{company_id}`.
* `InMemoryReplyBus` — process-local list of subscribers; used by tests.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import orjson


@dataclass(frozen=True, slots=True)
class ConversationEvent:
    """Superset of the old `ReplyEvent` — carries a `type` and optional payload dict."""

    company_id: uuid.UUID
    conversation_id: uuid.UUID
    type: str = "reply"
    message_id: uuid.UUID | None = None
    text: str | None = None
    sender_type: str = "bot"
    assigned_agent_id: uuid.UUID | None = None
    status: str | None = None
    confidence_score: float | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_json(self) -> bytes:
        return orjson.dumps(
            {
                "type": self.type,
                "company_id": str(self.company_id),
                "conversation_id": str(self.conversation_id),
                "message_id": str(self.message_id) if self.message_id else None,
                "text": self.text,
                "sender_type": self.sender_type,
                "assigned_agent_id": (
                    str(self.assigned_agent_id) if self.assigned_agent_id else None
                ),
                "status": self.status,
                "confidence_score": self.confidence_score,
                "payload": self.payload,
                "created_at": self.created_at.isoformat(),
            }
        )

    @staticmethod
    def channel_for(company_id: uuid.UUID) -> str:
        return f"reply:{company_id}"


# Preserve the Phase-8 name so existing imports (`from utl_shared.messaging import
# ReplyEvent`) keep working. ReplyEvent is a specialisation of ConversationEvent with
# `type="reply"` and message_id required.
@dataclass(frozen=True, slots=True)
class ReplyEvent:
    company_id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    text: str | None
    sender_type: str = "bot"
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_json(self) -> bytes:
        return self.as_conversation_event().to_json()

    def as_conversation_event(self) -> ConversationEvent:
        return ConversationEvent(
            company_id=self.company_id,
            conversation_id=self.conversation_id,
            type="reply",
            message_id=self.message_id,
            text=self.text,
            sender_type=self.sender_type,
            created_at=self.created_at,
        )

    @staticmethod
    def channel_for(company_id: uuid.UUID) -> str:
        return ConversationEvent.channel_for(company_id)


EventLike = ConversationEvent | ReplyEvent


def _normalize(event: EventLike) -> ConversationEvent:
    if isinstance(event, ReplyEvent):
        return event.as_conversation_event()
    return event


class ReplyBus(Protocol):
    async def publish(self, event: EventLike) -> None: ...


class InMemoryReplyBus:
    """Process-local bus. Subscribers register a callback; `publish` fans out."""

    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, list[Callable[[ConversationEvent], Awaitable[None]]]] = (
            {}
        )
        self.events: list[ConversationEvent] = []

    async def publish(self, event: EventLike) -> None:
        normalized = _normalize(event)
        self.events.append(normalized)
        for cb in list(self._subscribers.get(normalized.company_id, ())):
            await cb(normalized)

    def subscribe(
        self,
        company_id: uuid.UUID,
        callback: Callable[[ConversationEvent], Awaitable[None]],
    ) -> Callable[[], None]:
        self._subscribers.setdefault(company_id, []).append(callback)

        def _unsub() -> None:
            subs = self._subscribers.get(company_id)
            if not subs:
                return
            with_removed = [c for c in subs if c is not callback]
            if with_removed:
                self._subscribers[company_id] = with_removed
            else:
                self._subscribers.pop(company_id, None)

        return _unsub


class RedisReplyBus:
    """Redis-backed pub/sub. Publisher side is trivial; subscribe returns an async iter."""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    async def publish(self, event: EventLike) -> None:
        normalized = _normalize(event)
        await self._redis.publish(
            ConversationEvent.channel_for(normalized.company_id), normalized.to_json()
        )

    async def subscribe(
        self, company_id: uuid.UUID, *, stop: asyncio.Event | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(ConversationEvent.channel_for(company_id))
        try:
            while stop is None or not stop.is_set():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg is None:
                    continue
                data = msg.get("data")
                if data is None:
                    continue
                if isinstance(data, bytes):
                    data = data.decode("utf-8")
                yield orjson.loads(data)
        finally:
            await pubsub.unsubscribe(ConversationEvent.channel_for(company_id))
            await pubsub.close()


__all__ = [
    "ConversationEvent",
    "EventLike",
    "InMemoryReplyBus",
    "RedisReplyBus",
    "ReplyBus",
    "ReplyEvent",
]
