"""DTOs for /users."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field
from utl_shared.models.enums import UserStatus


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    status: UserStatus
    last_login_at: datetime | None
    created_at: datetime
    roles: list[str]


class UserListResponse(BaseModel):
    items: list[UserResponse]


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    status: UserStatus | None = None


class RoleAssignmentRequest(BaseModel):
    role_id: uuid.UUID


class InviteCreateRequest(BaseModel):
    email: EmailStr
    role_id: uuid.UUID


class InviteResponse(BaseModel):
    id: uuid.UUID
    email: str
    role_id: uuid.UUID
    expires_at: datetime
    accept_url: str


class InviteAcceptRequest(BaseModel):
    token: str = Field(min_length=1, max_length=4096)
    password: str = Field(min_length=8, max_length=1024)
    full_name: str | None = Field(default=None, max_length=255)


class InviteAcceptResponse(BaseModel):
    user_id: uuid.UUID
    company_id: uuid.UUID
    email: str


__all__ = [
    "InviteAcceptRequest",
    "InviteAcceptResponse",
    "InviteCreateRequest",
    "InviteResponse",
    "RoleAssignmentRequest",
    "UserListResponse",
    "UserResponse",
    "UserUpdateRequest",
]
