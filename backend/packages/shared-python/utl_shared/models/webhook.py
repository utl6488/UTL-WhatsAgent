"""Idempotency ledger for inbound webhooks (Meta today, Stripe later).

Every accepted webhook is written here *before* any downstream work. Duplicate
`(source, external_id)` short-circuits the request path. Not tenant-scoped: at receive
time we may not yet know the company (resolution happens during processing).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, UniqueConstraint, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, uuid_pk
from utl_shared.models.enums import (
    WEBHOOK_SOURCE_ENUM,
    WEBHOOK_STATUS_ENUM,
    WebhookSource,
    WebhookStatus,
)


class WebhookEvent(Base):
    """One row per delivery from an external system."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_webhook_events_source_external_id"),
    )

    id: Mapped[Any] = uuid_pk()
    source: Mapped[WebhookSource] = mapped_column(
        SAEnum(
            WebhookSource,
            name=WEBHOOK_SOURCE_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
    )
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(jsonb_type(), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[WebhookStatus] = mapped_column(
        SAEnum(
            WebhookStatus,
            name=WEBHOOK_STATUS_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=WebhookStatus.RECEIVED,
        server_default=WebhookStatus.RECEIVED.value,
    )
    error: Mapped[str | None] = mapped_column(String(2048), nullable=True)


__all__ = ["WebhookEvent"]
