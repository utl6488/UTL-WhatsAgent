"""DTOs for /whatsapp/accounts."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


class WhatsAppAccountListResponse(BaseModel):
    items: list[WhatsAppAccountResponse]


class WhatsAppAccountCreateRequest(BaseModel):
    phone_number_id: str = Field(min_length=1, max_length=64)
    waba_id: str = Field(min_length=1, max_length=64)
    display_phone: str = Field(min_length=1, max_length=32)
    display_name: str | None = Field(default=None, max_length=255)
    access_token: str = Field(min_length=1, max_length=4096)
    webhook_verify_token: str = Field(min_length=1, max_length=255)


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
