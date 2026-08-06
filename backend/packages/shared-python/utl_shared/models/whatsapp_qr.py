"""Storage for Baileys (WhatsApp Web) auth state + pairing session lifecycle.

Baileys' `AuthenticationState` interface has two halves:

* `creds` — a small JSON blob (registration id, noise keys, identity keys,
  signed pre-key, me.id, routing info, adv secret). One per account.
* `keys`  — many small entries keyed by `(key_type, key_id)`: pre-keys,
  session records, sender keys, app-state-sync keys/versions.

We split them into two tables mirroring that shape. Both are encrypted at rest
using the same `TokenCipher` KEK that protects Cloud-API access tokens — the
Baileys blob is full-account-takeover material if leaked.

`WhatsAppQrSession` tracks one pairing attempt (or resumed session) so the
frontend SSE stream + audit trail have something authoritative to reference.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    LargeBinary,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk
from utl_shared.models.enums import WhatsAppQrSessionStatus


class WhatsAppQrCredentials(Base, TenantMixin, TimestampMixin):
    """One `AuthenticationCreds` blob per Baileys-paired account."""

    __tablename__ = "wa_qr_credentials"
    __table_args__ = (
        UniqueConstraint(
            "whatsapp_account_id", name="uq_wa_qr_credentials_whatsapp_account_id"
        ),
    )

    id: Mapped[Any] = uuid_pk()
    whatsapp_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Fernet ciphertext of the JSON-serialised `AuthenticationCreds` object.
    # Stored as bytea because Fernet output is base64 already, but bytea keeps
    # the door open for a raw AES-GCM format later without a schema change.
    creds_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class WhatsAppQrKey(Base, TenantMixin):
    """One row per `(key_type, key_id)` in Baileys' key store."""

    __tablename__ = "wa_qr_keys"
    __table_args__ = (
        PrimaryKeyConstraint(
            "whatsapp_account_id",
            "key_type",
            "key_id",
            name="pk_wa_qr_keys",
        ),
    )

    whatsapp_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    # `pre-key`, `session`, `sender-key`, `app-state-sync-key`,
    # `app-state-sync-version`, `sender-key-memory`.
    key_type: Mapped[str] = mapped_column(String(64), nullable=False)
    key_id: Mapped[str] = mapped_column(String(255), nullable=False)
    value_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class WhatsAppQrSession(Base, TenantMixin):
    """One pairing session (short-lived) or resumed WS session (long-lived)."""

    __tablename__ = "wa_qr_sessions"

    id: Mapped[Any] = uuid_pk()
    whatsapp_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Nullable because sessions can be created by a scheduler on cold-start
    # resume (no user in the loop). Populated for user-initiated pairing.
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=WhatsAppQrSessionStatus.PENDING.value,
        server_default=WhatsAppQrSessionStatus.PENDING.value,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Timestamp the user checked the ToS/ban-risk acknowledgement in the UI.
    # Persisted so we can prove informed consent if a number gets banned.
    risk_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


__all__ = [
    "WhatsAppQrCredentials",
    "WhatsAppQrKey",
    "WhatsAppQrSession",
]
