"""Registered WhatsApp Business Account phones per tenant.

Each row maps a Meta `phone_number_id` back to the owning tenant and holds the
credentials the gateway needs to accept webhooks and send messages. The access token
is stored encrypted (fernet, KEK from the secrets provider) — the encryption wrapper
lives outside the ORM so this model just persists an opaque ciphertext blob.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models.base import Base, SoftDeleteMixin, TenantMixin, TimestampMixin, uuid_pk


class WhatsAppAccount(Base, TenantMixin, TimestampMixin, SoftDeleteMixin):
    """One WABA phone connected to a tenant."""

    __tablename__ = "whatsapp_accounts"
    __table_args__ = (
        # `phone_number_id` is Meta-scoped globally; the DB-level uniqueness prevents two
        # tenants from claiming the same phone (which would silently mis-route webhooks).
        UniqueConstraint("phone_number_id", name="uq_whatsapp_accounts_phone_number_id"),
    )

    id: Mapped[Any] = uuid_pk()
    phone_number_id: Mapped[str] = mapped_column(String(64), nullable=False)
    waba_id: Mapped[str] = mapped_column(String(64), nullable=False)
    display_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_token_encrypted: Mapped[str] = mapped_column(String(4096), nullable=False)
    webhook_verify_token: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default="active"
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


__all__ = ["WhatsAppAccount"]
