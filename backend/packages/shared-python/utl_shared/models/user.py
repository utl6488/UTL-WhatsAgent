"""Human operator record + refresh-token family tracking."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import inet_type
from utl_shared.models.base import Base, SoftDeleteMixin, TenantMixin, TimestampMixin, uuid_pk
from utl_shared.models.enums import USER_STATUS_ENUM, UserStatus


class User(Base, TenantMixin, TimestampMixin, SoftDeleteMixin):
    """A tenant operator. Email is unique per company (case-insensitive)."""

    __tablename__ = "users"
    __table_args__ = (
        # Case-insensitive uniqueness — enforced in the migration via a functional index.
        UniqueConstraint("company_id", "email", name="uq_users_company_id_email"),
    )

    id: Mapped[Any] = uuid_pk()
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[UserStatus] = mapped_column(
        SAEnum(
            UserStatus,
            name=USER_STATUS_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=UserStatus.INVITED,
        server_default=UserStatus.INVITED.value,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RefreshToken(Base):
    """Rotation family for a single user session.

    `family_id` groups all rotations of one issue-refresh chain. Presenting a token
    that has already been marked used revokes the entire family (reuse detection).
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[Any] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    hashed_token: Mapped[str] = mapped_column(String(512), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ip: Mapped[str | None] = mapped_column(inet_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


__all__ = ["RefreshToken", "User"]
