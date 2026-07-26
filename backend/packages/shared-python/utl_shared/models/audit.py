"""Append-only audit log of tenant-scoped mutations.

Partitioning by `created_at` (monthly) is introduced in Phase 12; for Phase 2 this
lands as a plain table so seeding + auth flow can start writing rows immediately.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import inet_type, jsonb_type
from utl_shared.models.base import Base, TenantMixin, uuid_pk


class AuditLog(Base, TenantMixin):
    """A single audited action performed against a tenant resource."""

    __tablename__ = "audit_logs"

    id: Mapped[Any] = uuid_pk()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    audit_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    ip: Mapped[str | None] = mapped_column(inet_type(), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


__all__ = ["AuditLog"]
