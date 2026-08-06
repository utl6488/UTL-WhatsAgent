"""DTOs for /whatsapp/accounts."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator
from utl_shared.models.enums import WhatsAppChannelType


class WhatsAppAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    phone_number_id: str
    waba_id: str
    display_phone: str
    display_name: str | None
    status: str
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # QR-Web additions. Cloud-API accounts leave the qr_* fields null.
    channel_type: WhatsAppChannelType = WhatsAppChannelType.CLOUD_API
    qr_paired_at: datetime | None = None
    qr_last_disconnect_reason: str | None = None


class WhatsAppAccountListResponse(BaseModel):
    items: list[WhatsAppAccountResponse]


class WhatsAppAccountCreateRequest(BaseModel):
    """Create request works for both channel types.

    Cloud API: all fields required (existing behaviour).
    QR Web: `phone_number_id`, `waba_id`, `access_token`, `webhook_verify_token`
    are optional — populated after pairing. Only `display_phone` (a
    user-supplied placeholder like "pending pairing") and `display_name` are
    required so we have something to show in the accounts list until the QR
    scan completes.
    """

    channel_type: WhatsAppChannelType = WhatsAppChannelType.CLOUD_API
    phone_number_id: str | None = Field(default=None, max_length=64)
    waba_id: str | None = Field(default=None, max_length=64)
    display_phone: str = Field(min_length=1, max_length=32)
    display_name: str | None = Field(default=None, max_length=255)
    access_token: str | None = Field(default=None, min_length=1, max_length=4096)
    webhook_verify_token: str | None = Field(default=None, min_length=1, max_length=255)

    @model_validator(mode="after")
    def _validate_by_channel(self) -> "WhatsAppAccountCreateRequest":
        if self.channel_type == WhatsAppChannelType.CLOUD_API:
            missing = [
                name
                for name in ("phone_number_id", "waba_id", "access_token", "webhook_verify_token")
                if getattr(self, name) in (None, "")
            ]
            if missing:
                raise ValueError(f"Cloud API accounts require: {', '.join(missing)}")
        return self


class WhatsAppAccountUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    access_token: str | None = Field(default=None, min_length=1, max_length=4096)
    webhook_verify_token: str | None = Field(default=None, min_length=1, max_length=255)
    status: str | None = Field(default=None, max_length=32)


__all__ = [
    "WhatsAppAccountCreateRequest",
    "WhatsAppAccountListResponse",
    "WhatsAppAccountResponse",
    "WhatsAppAccountUpdateRequest",
]
