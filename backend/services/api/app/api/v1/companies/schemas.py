"""DTOs for /companies."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from utl_shared.models.enums import CompanyStatus


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    status: CompanyStatus
    plan_id: uuid.UUID | None
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    settings: dict[str, Any] | None = None


__all__ = ["CompanyResponse", "CompanyUpdateRequest"]
