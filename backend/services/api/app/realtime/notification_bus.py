"""Process-wide notification-bus accessor.

Mirrors `reply_bus`: prod wires the Redis-backed impl from `main.py`'s lifespan;
tests inject `InMemoryNotificationBus` via `set_notification_bus` so the fanout is
observable without Redis.
"""

from __future__ import annotations

from utl_shared.messaging import InMemoryNotificationBus, NotificationBus

_bus: NotificationBus | None = None


def get_notification_bus() -> NotificationBus:
    global _bus
    if _bus is None:
        _bus = InMemoryNotificationBus()
    return _bus


def set_notification_bus(bus: NotificationBus) -> None:
    global _bus
    _bus = bus


def reset_notification_bus() -> None:
    global _bus
    _bus = None


__all__ = ["get_notification_bus", "reset_notification_bus", "set_notification_bus"]
