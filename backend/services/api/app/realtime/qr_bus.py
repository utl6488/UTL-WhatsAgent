"""Process-wide QR-bus accessor.

Mirrors `reply_bus` and `notification_bus`: prod wires the Redis-backed impl
from `main.py`'s lifespan when `ENABLE_REALTIME_BUS=true`; tests inject
`InMemoryQrBus` via `set_qr_bus` so pairing frames are observable without Redis.
"""

from __future__ import annotations

from utl_shared.messaging import InMemoryQrBus, QrBus

_bus: QrBus | None = None


def get_qr_bus() -> QrBus:
    global _bus
    if _bus is None:
        _bus = InMemoryQrBus()
    return _bus


def set_qr_bus(bus: QrBus) -> None:
    global _bus
    _bus = bus


def reset_qr_bus() -> None:
    global _bus
    _bus = None


__all__ = ["get_qr_bus", "reset_qr_bus", "set_qr_bus"]
