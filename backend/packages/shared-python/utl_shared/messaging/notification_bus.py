"""Realtime pub/sub for tenant notifications.

Mirrors the `ReplyBus` design so operators can reuse mental model + wiring:

* `RedisNotificationBus`   — production. Channel is `notification:{company_id}`.
* `InMemoryNotificationBus` — process-local; used by tests and dev fallback.

An event addressed to `user_id=None` is a tenant-broadcast; per-user events carry
the recipient's user_id. Consumers (the SSE stream) filter locally.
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
class NotificationEvent:
    """One notification, ready for realtime dispatch."""

    company_id: uuid.UUID
    notification_id: uuid.UUID
    type: str
    title: str
    body: str = ""
    # user_id=None => tenant-broadcast (every subscriber in the tenant receives it).
    user_id: uuid.UUID | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_json(self) -> bytes:
        return orjson.dumps(
            {
                "company_id": str(self.company_id),
                "notification_id": str(self.notification_id),
                "user_id": str(self.user_id) if self.user_id else None,
                "type": self.type,
                "title": self.title,
                "body": self.body,
                "payload": self.payload,
                "created_at": self.created_at.isoformat(),
            }
        )

    @staticmethod
    def channel_for(company_id: uuid.UUID) -> str:
        return f"notification:{company_id}"


class NotificationBus(Protocol):
    async def publish(self, event: NotificationEvent) -> None: ...


class InMemoryNotificationBus:
    """Process-local pub/sub. Tests + dev when Redis is off."""

    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, list[Callable[[NotificationEvent], Awaitable[None]]]] = (
            {}
        )
        self.events: list[NotificationEvent] = []

    async def publish(self, event: NotificationEvent) -> None:
        self.events.append(event)
        for cb in list(self._subscribers.get(event.company_id, ())):
            await cb(event)

    def subscribe(
        self,
        company_id: uuid.UUID,
        callback: Callable[[NotificationEvent], Awaitable[None]],
    ) -> Callable[[], None]:
        self._subscribers.setdefault(company_id, []).append(callback)

        def _unsub() -> None:
            subs = self._subscribers.get(company_id)
            if not subs:
                return
            remaining = [c for c in subs if c is not callback]
            if remaining:
                self._subscribers[company_id] = remaining
            else:
                self._subscribers.pop(company_id, None)

        return _unsub


class RedisNotificationBus:
    """Redis-backed pub/sub. Same channel semantics as `RedisReplyBus`."""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    async def publish(self, event: NotificationEvent) -> None:
        await self._redis.publish(NotificationEvent.channel_for(event.company_id), event.to_json())

    async def subscribe(
        self, company_id: uuid.UUID, *, stop: asyncio.Event | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(NotificationEvent.channel_for(company_id))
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
            await pubsub.unsubscribe(NotificationEvent.channel_for(company_id))
            await pubsub.close()


__all__ = [
    "InMemoryNotificationBus",
    "NotificationBus",
    "NotificationEvent",
    "RedisNotificationBus",
]
