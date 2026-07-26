"""Conversations, messages, and their attachments.

A conversation is one customer's dialogue with one connected WABA phone. Messages are
append-only rows; the same customer talking to two of a tenant's phones is two
conversations. `messages.wamid` is globally unique across the tenant to make dedupe
trivial for the ingestion worker.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, Uuid, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk
from utl_shared.models.enums import (
    CONVERSATION_STATUS_ENUM,
    MESSAGE_CONTENT_TYPE_ENUM,
    MESSAGE_DIRECTION_ENUM,
    MESSAGE_SENDER_TYPE_ENUM,
    MESSAGE_STATUS_ENUM,
    ConversationStatus,
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
)


class Conversation(Base, TenantMixin, TimestampMixin):
    """One customer paired with one WABA phone. Bot/agent state lives on the row."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index(
            "ix_conversations_company_last_message",
            "company_id",
            "last_message_at",
        ),
    )

    id: Mapped[Any] = uuid_pk()
    whatsapp_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    contact_wa_id: Mapped[str] = mapped_column(String(64), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[ConversationStatus] = mapped_column(
        SAEnum(
            ConversationStatus,
            name=CONVERSATION_STATUS_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=ConversationStatus.BOT,
        server_default=ConversationStatus.BOT.value,
    )
    assigned_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    settings: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(Base, TenantMixin):
    """One row per WhatsApp message. Append-only, partitioned in a later phase."""

    __tablename__ = "messages"
    __table_args__ = (
        Index(
            "ix_messages_company_conv_created",
            "company_id",
            "conversation_id",
            "created_at",
        ),
    )

    id: Mapped[Any] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    wamid: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    direction: Mapped[MessageDirection] = mapped_column(
        SAEnum(
            MessageDirection,
            name=MESSAGE_DIRECTION_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
    )
    sender_type: Mapped[MessageSenderType] = mapped_column(
        SAEnum(
            MessageSenderType,
            name=MESSAGE_SENDER_TYPE_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
    )
    content_type: Mapped[MessageContentType] = mapped_column(
        SAEnum(
            MessageContentType,
            name=MESSAGE_CONTENT_TYPE_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=MessageContentType.TEXT,
        server_default=MessageContentType.TEXT.value,
    )
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    status: Mapped[MessageStatus] = mapped_column(
        SAEnum(
            MessageStatus,
            name=MESSAGE_STATUS_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=MessageStatus.RECEIVED,
        server_default=MessageStatus.RECEIVED.value,
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[dict[str, Any] | None] = mapped_column(jsonb_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MessageAttachment(Base):
    """Object-store pointer for media that arrived with a message."""

    __tablename__ = "message_attachments"

    id: Mapped[Any] = uuid_pk()
    message_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    object_key: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


__all__ = ["Conversation", "Message", "MessageAttachment"]
