"""DTOs for /roles."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    company_id: uuid.UUID | None
    permissions: list[str]


class RoleListResponse(BaseModel):
    items: list[RoleResponse]


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=512)
    permission_codes: list[str] = Field(default_factory=list, max_length=200)


class RoleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=512)
    permission_codes: list[str] | None = Field(default=None, max_length=200)


__all__ = [
    "RoleCreateRequest",
    "RoleListResponse",
    "RoleResponse",
    "RoleUpdateRequest",
]
