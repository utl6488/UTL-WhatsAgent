"""Cross-service messaging primitives.

Presently exports the reply-event bus used by the AI worker to notify the API of a
freshly produced assistant reply (Phase 8 SSE stub). aio-pika helpers still live in
each service; they'll consolidate here when the queue topology stabilises.
"""

from utl_shared.messaging.notification_bus import (
    InMemoryNotificationBus,
    NotificationBus,
    NotificationEvent,
    RedisNotificationBus,
)
from utl_shared.messaging.qr_bus import (
    QR_CONTROL_CHANNEL,
    InMemoryQrBus,
    QrBus,
    QrControlCommand,
    QrControlType,
    QrEvent,
    QrEventType,
    RedisQrBus,
)
from utl_shared.messaging.reply_bus import (
    ConversationEvent,
    EventLike,
    InMemoryReplyBus,
    RedisReplyBus,
    ReplyBus,
    ReplyEvent,
)

__all__ = [
    "ConversationEvent",
    "EventLike",
    "InMemoryNotificationBus",
    "InMemoryQrBus",
    "InMemoryReplyBus",
    "NotificationBus",
    "NotificationEvent",
    "QR_CONTROL_CHANNEL",
    "QrBus",
    "QrControlCommand",
    "QrControlType",
    "QrEvent",
    "QrEventType",
    "RedisNotificationBus",
    "RedisQrBus",
    "RedisReplyBus",
    "ReplyBus",
    "ReplyEvent",
]
