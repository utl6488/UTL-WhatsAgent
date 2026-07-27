"""Process-wide reply-bus accessor.

In production the SSE route consumes reply events from Redis pub/sub. Tests inject an
`InMemoryReplyBus` via `set_reply_bus` so the fanout is observable without Redis.
"""

from __future__ import annotations

from utl_shared.messaging import InMemoryReplyBus, ReplyBus

_bus: ReplyBus | None = None


def get_reply_bus() -> ReplyBus:
    global _bus
    if _bus is None:
        _bus = InMemoryReplyBus()
    return _bus


def set_reply_bus(bus: ReplyBus) -> None:
    global _bus
    _bus = bus


def reset_reply_bus() -> None:
    global _bus
    _bus = None


__all__ = ["get_reply_bus", "reset_reply_bus", "set_reply_bus"]
