"""Canonical inbound event shape (mirrors @utl/shared-node schemas).

The gateway publishes JSON matching this shape; the worker validates + persists it.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class InboundMedia(BaseModel):
    id: str | None = None
    mime_type: str | None = None
    sha256: str | None = None
    object_key: str | None = None


class InboundMessageContent(BaseModel):
    wamid: str
    type: str
    text: str | None = None
    media: InboundMedia | None = None
    context: dict[str, Any] | None = None
    timestamp: str


class InboundConversationKey(BaseModel):
    wa_id: str
    contact_name: str | None = None


class InboundMessageEnvelope(BaseModel):
    """Match `services/whatsapp-gateway/src/schemas.ts::inboundMessageEnvelopeSchema`."""

    model_config = ConfigDict(extra="allow")

    schema_version: str = "1.0.0"
    event_id: str
    company_id: uuid.UUID
    whatsapp_account_id: uuid.UUID
    conversation_key: InboundConversationKey
    message: InboundMessageContent
    raw: Any = None


class StatusUpdate(BaseModel):
    """Match `services/whatsapp-gateway/src/schemas.ts::statusUpdateSchema`."""

    model_config = ConfigDict(extra="allow")

    schema_version: str = "1.0.0"
    event_id: str
    company_id: uuid.UUID
    whatsapp_account_id: uuid.UUID
    wamid: str
    status: str
    timestamp: str
    error: dict[str, Any] | None = None
    raw: Any = None


def parse_meta_timestamp(raw: str) -> datetime:
    """Meta ships Unix seconds as a string; ISO8601 is also accepted."""

    if raw.isdigit():
        return datetime.fromtimestamp(int(raw), tz=UTC)
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


__all__ = [
    "InboundConversationKey",
    "InboundMedia",
    "InboundMessageContent",
    "InboundMessageEnvelope",
    "StatusUpdate",
    "parse_meta_timestamp",
]
