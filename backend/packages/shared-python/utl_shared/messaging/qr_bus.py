"""Realtime pub/sub for WhatsApp QR pairing sessions.

Mirrors `NotificationBus` / `ReplyBus` — same in-memory + Redis pattern. The
producer is the `whatsapp-qr-gateway` (Node), the consumer is the api's SSE
endpoint. The Redis channel is per-session (not per-tenant) because each QR
scan flow is short-lived and scoped to a single dialog.

Two channels per session-id:

* `qr:session:{session_id}` — data plane. Frames: `qr`, `paired`, `closed`,
  `error`. Consumed by the API's SSE endpoint.
* `qr:control` — control plane. One-shot commands the API publishes for the
  gateway to act on: `start`, `stop`, `logout`. Consumed by every gateway pod
  (they self-select ownership via a consistent hash of `whatsapp_account_id`).

Both planes are Redis-only — we don't want AMQP durability here because a
missed QR frame is meaningless past its 20 s expiry and a missed start command
just means the frontend gets an error and retries.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

import orjson

QrEventType = Literal["qr", "paired", "closed", "error"]
QrControlType = Literal["start", "stop", "logout"]

# Channel used for the control plane (single, tenant-agnostic). Every gateway
# pod subscribes; each pod decides whether it owns the target account by
# consistent-hashing the whatsapp_account_id against its pod hostname.
QR_CONTROL_CHANNEL = "qr:control"


@dataclass(frozen=True, slots=True)
class QrEvent:
    """One QR-session event, addressed to a single session_id."""

    session_id: uuid.UUID
    type: QrEventType
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_json(self) -> bytes:
        return orjson.dumps(
            {
                "session_id": str(self.session_id),
                "type": self.type,
                "payload": self.payload,
                "created_at": self.created_at.isoformat(),
            }
        )

    @staticmethod
    def channel_for(session_id: uuid.UUID) -> str:
        return f"qr:session:{session_id}"


@dataclass(frozen=True, slots=True)
class QrControlCommand:
    """One control command for the gateway."""

    type: QrControlType
    whatsapp_account_id: uuid.UUID
    session_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_json(self) -> bytes:
        return orjson.dumps(
            {
                "type": self.type,
                "whatsapp_account_id": str(self.whatsapp_account_id),
                "session_id": str(self.session_id) if self.session_id else None,
                "company_id": str(self.company_id) if self.company_id else None,
                "created_at": self.created_at.isoformat(),
            }
        )


class QrBus(Protocol):
    async def publish_event(self, event: QrEvent) -> None: ...
    async def publish_control(self, command: QrControlCommand) -> None: ...


class InMemoryQrBus:
    """Process-local pub/sub. Tests + dev when Redis is off."""

    def __init__(self) -> None:
        self._event_subs: dict[uuid.UUID, list[Callable[[QrEvent], Awaitable[None]]]] = {}
        self._control_subs: list[Callable[[QrControlCommand], Awaitable[None]]] = []
        self.events: list[QrEvent] = []
        self.controls: list[QrControlCommand] = []

    async def publish_event(self, event: QrEvent) -> None:
        self.events.append(event)
        for cb in list(self._event_subs.get(event.session_id, ())):
            await cb(event)

    async def publish_control(self, command: QrControlCommand) -> None:
        self.controls.append(command)
        for cb in list(self._control_subs):
            await cb(command)

    def subscribe_events(
        self,
        session_id: uuid.UUID,
        callback: Callable[[QrEvent], Awaitable[None]],
    ) -> Callable[[], None]:
        self._event_subs.setdefault(session_id, []).append(callback)

        def _unsub() -> None:
            subs = self._event_subs.get(session_id)
            if not subs:
                return
            remaining = [c for c in subs if c is not callback]
            if remaining:
                self._event_subs[session_id] = remaining
            else:
                self._event_subs.pop(session_id, None)

        return _unsub


class RedisQrBus:
    """Redis-backed pub/sub. Publisher side is trivial; subscribe returns an async iter."""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    async def publish_event(self, event: QrEvent) -> None:
        await self._redis.publish(QrEvent.channel_for(event.session_id), event.to_json())

    async def publish_control(self, command: QrControlCommand) -> None:
        await self._redis.publish(QR_CONTROL_CHANNEL, command.to_json())

    async def subscribe_events(
        self, session_id: uuid.UUID, *, stop: asyncio.Event | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(QrEvent.channel_for(session_id))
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
            await pubsub.unsubscribe(QrEvent.channel_for(session_id))
            await pubsub.close()


__all__ = [
    "QR_CONTROL_CHANNEL",
    "InMemoryQrBus",
    "QrBus",
    "QrControlCommand",
    "QrControlType",
    "QrEvent",
    "QrEventType",
    "RedisQrBus",
]
