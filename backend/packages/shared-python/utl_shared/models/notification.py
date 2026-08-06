"""In-app notifications + per-user delivery preferences.

`Notification` is tenant-scoped. A NULL `user_id` means "broadcast to every user
in the company" (used for system-wide events like usage alerts). Read state lives
on the row (`read_at`) — the frontend's `read` flag maps to `read_at IS NOT NULL`.

`NotificationPreference` is one row per (user, event_type). Rows are created lazily
on first PATCH; the router applies safe defaults for any event_type not persisted.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, PrimaryKeyConstraint, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, uuid_pk


class Notification(Base, TenantMixin):
    """One notification event addressed to a tenant, optionally to a specific user."""

    __tablename__ = "notifications"

    id: Mapped[Any] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    payload: Mapped[dict[str, Any] | None] = mapped_column(jsonb_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(Base):
    """Per-user delivery preferences by event type."""

    __tablename__ = "notification_preferences"
    __table_args__ = (PrimaryKeyConstraint("user_id", "event_type", name="pk_notification_preferences"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    in_app_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    email_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


NOTIFICATION_EVENT_TYPES: tuple[str, ...] = (
    "new_message",
    "handoff",
    "user_invited",
    "kb_indexed",
    "prompt_published",
    "usage_alert",
    "system",
)


__all__ = [
    "NOTIFICATION_EVENT_TYPES",
    "Notification",
    "NotificationPreference",
]
