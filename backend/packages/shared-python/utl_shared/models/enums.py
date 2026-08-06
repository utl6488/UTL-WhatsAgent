"""Native Postgres enums used by Phase-2 models.

Grouped in one module so Alembic imports them from a single place and so callers
can reuse the same `Enum` types across ORM columns and Pydantic DTOs.
"""

from __future__ import annotations

from enum import StrEnum


class CompanyStatus(StrEnum):
    """Lifecycle state of a tenant."""

    TRIAL = "trial"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CLOSED = "closed"


class UserStatus(StrEnum):
    """Lifecycle state of a human operator."""

    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class WebhookSource(StrEnum):
    """Origin of an inbound webhook event captured in the idempotency ledger."""

    META = "meta"
    STRIPE = "stripe"


class WebhookStatus(StrEnum):
    """Processing lifecycle of a webhook event."""

    RECEIVED = "received"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class ConversationStatus(StrEnum):
    """State machine for a customer conversation.

    * `bot`             — automated flow is handling replies.
    * `handoff_pending` — bot flagged low confidence; awaiting an available agent.
    * `human`           — an agent has claimed the conversation.
    * `closed`          — conversation is done (auto-close TTL or agent action).
    """

    BOT = "bot"
    HANDOFF_PENDING = "handoff_pending"
    HUMAN = "human"
    CLOSED = "closed"


class MessageDirection(StrEnum):
    """Which way the message is travelling relative to the tenant."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"


class MessageSenderType(StrEnum):
    """Who authored the message body."""

    CUSTOMER = "customer"
    BOT = "bot"
    AGENT = "agent"
    SYSTEM = "system"


class MessageStatus(StrEnum):
    """Delivery lifecycle mirroring Meta's status callbacks."""

    RECEIVED = "received"
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


class MessageContentType(StrEnum):
    """Payload shape carried by the message."""

    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    DOCUMENT = "document"
    STICKER = "sticker"
    INTERACTIVE = "interactive"
    BUTTON = "button"
    LOCATION = "location"
    REACTION = "reaction"
    CONTACTS = "contacts"
    UNKNOWN = "unknown"


class KbDocumentStatus(StrEnum):
    """Ingestion lifecycle for a knowledge-base document."""

    PENDING = "pending"
    UPLOADED = "uploaded"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    READY = "ready"
    FAILED = "failed"


class KbSourceType(StrEnum):
    """Where the document originated."""

    UPLOAD = "upload"
    URL = "url"
    API = "api"


class WhatsAppChannelType(StrEnum):
    """How a WhatsApp number is connected to the platform.

    * `cloud_api` — Meta Cloud API using a WABA access token (default).
    * `qr_web`    — WhatsApp Web multi-device protocol via Baileys; user scans
                    a QR code from their phone to pair.
    """

    CLOUD_API = "cloud_api"
    QR_WEB = "qr_web"


class WhatsAppQrSessionStatus(StrEnum):
    """State machine for a QR pairing session.

    `pending`       — session row created; gateway hasn't opened the WS yet.
    `awaiting_scan` — WS is up, at least one QR emitted, waiting for the user.
    `pairing`       — user scanned; Baileys is exchanging keys.
    `connected`     — pair success; the linked device is live.
    `disconnected`  — user cancelled or gateway restarted; not logged out.
    `logged_out`    — user removed the device from their phone; re-scan needed.
    `error`         — unrecoverable error; see `error_reason`.
    """

    PENDING = "pending"
    AWAITING_SCAN = "awaiting_scan"
    PAIRING = "pairing"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    LOGGED_OUT = "logged_out"
    ERROR = "error"


# Native pg enum names used by Alembic. Kept in one place so migrations and models
# never drift on the enum type identifier.
COMPANY_STATUS_ENUM = "company_status"
USER_STATUS_ENUM = "user_status"
WEBHOOK_SOURCE_ENUM = "webhook_source"
WEBHOOK_STATUS_ENUM = "webhook_status"
CONVERSATION_STATUS_ENUM = "conversation_status"
MESSAGE_DIRECTION_ENUM = "message_direction"
MESSAGE_SENDER_TYPE_ENUM = "message_sender_type"
MESSAGE_STATUS_ENUM = "message_status"
MESSAGE_CONTENT_TYPE_ENUM = "message_content_type"
KB_DOCUMENT_STATUS_ENUM = "kb_document_status"
KB_SOURCE_TYPE_ENUM = "kb_source_type"
WHATSAPP_CHANNEL_TYPE_ENUM = "whatsapp_channel_type"
WHATSAPP_QR_SESSION_STATUS_ENUM = "whatsapp_qr_session_status"


__all__ = [
    "COMPANY_STATUS_ENUM",
    "CONVERSATION_STATUS_ENUM",
    "KB_DOCUMENT_STATUS_ENUM",
    "KB_SOURCE_TYPE_ENUM",
    "MESSAGE_CONTENT_TYPE_ENUM",
    "MESSAGE_DIRECTION_ENUM",
    "MESSAGE_SENDER_TYPE_ENUM",
    "MESSAGE_STATUS_ENUM",
    "USER_STATUS_ENUM",
    "WEBHOOK_SOURCE_ENUM",
    "WEBHOOK_STATUS_ENUM",
    "WHATSAPP_CHANNEL_TYPE_ENUM",
    "WHATSAPP_QR_SESSION_STATUS_ENUM",
    "CompanyStatus",
    "ConversationStatus",
    "KbDocumentStatus",
    "KbSourceType",
    "MessageContentType",
    "MessageDirection",
    "MessageSenderType",
    "MessageStatus",
    "UserStatus",
    "WebhookSource",
    "WebhookStatus",
    "WhatsAppChannelType",
    "WhatsAppQrSessionStatus",
]
