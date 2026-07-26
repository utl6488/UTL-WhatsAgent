"""DTOs for /conversations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from utl_shared.models.enums import (
    ConversationStatus,
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    whatsapp_account_id: uuid.UUID
    contact_wa_id: str
    contact_name: str | None
    status: ConversationStatus
    assigned_agent_id: uuid.UUID | None
    language: str | None
    summary: str | None
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    wamid: str
    direction: MessageDirection
    sender_type: MessageSenderType
    content_type: MessageContentType
    text: str | None
    payload: dict[str, Any]
    status: MessageStatus
    sent_at: datetime | None
    delivered_at: datetime | None
    read_at: datetime | None
    created_at: datetime


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    next_cursor: str | None = None


__all__ = [
    "ConversationListResponse",
    "ConversationResponse",
    "MessageListResponse",
    "MessageResponse",
]
