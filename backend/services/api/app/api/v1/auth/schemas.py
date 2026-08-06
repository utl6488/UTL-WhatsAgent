"""Request/response DTOs for /auth."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    company_slug: str | None = Field(default=None, max_length=64)
    owner_email: EmailStr
    owner_password: str = Field(min_length=8, max_length=1024)
    owner_full_name: str | None = Field(default=None, max_length=255)


class RegisterResponse(BaseModel):
    company_id: uuid.UUID
    company_slug: str
    owner_user_id: uuid.UUID


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    access_expires_at: datetime
    refresh_expires_at: datetime


class MeResponse(BaseModel):
    user_id: uuid.UUID
    company_id: uuid.UUID
    roles: list[str]
    perms: list[str]


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=4096)
    password: str = Field(min_length=8, max_length=1024)


__all__ = [
    "ForgotPasswordRequest",
    "LoginRequest",
    "LogoutRequest",
    "MeResponse",
    "RefreshRequest",
    "RegisterRequest",
    "RegisterResponse",
    "ResetPasswordRequest",
    "TokenResponse",
]
