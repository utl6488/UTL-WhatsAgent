"""Pending user invitations.

Each row represents an outstanding "click this link to join the tenant" token. The
token itself is 512-bit random urlsafe; only its argon2 hash is persisted so a DB
dump does not yield working invites. The row also names a role to grant on acceptance
so the inviter's intent survives even if roles get renamed later.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models.base import Base, TenantMixin, uuid_pk


class InviteToken(Base, TenantMixin):
    """One outstanding invitation. Consumed on `POST /invites/accept`."""

    __tablename__ = "invite_tokens"

    id: Mapped[Any] = uuid_pk()
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    hashed_token: Mapped[str] = mapped_column(String(512), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


__all__ = ["InviteToken"]
