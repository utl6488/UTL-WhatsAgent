"""DTOs for /prompts."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PromptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    version: int
    system_message: str
    user_template: str | None
    published_at: datetime | None
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class PromptListResponse(BaseModel):
    items: list[PromptResponse]


class PromptCreateRequest(BaseModel):
    """Create a new prompt template at version 1."""

    name: str = Field(min_length=1, max_length=128)
    system_message: str = Field(min_length=1, max_length=8000)
    user_template: str | None = Field(default=None, max_length=8000)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class PromptVersionCreateRequest(BaseModel):
    """Create a new version of an existing prompt."""

    system_message: str = Field(min_length=1, max_length=8000)
    user_template: str | None = Field(default=None, max_length=8000)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


__all__ = [
    "PromptCreateRequest",
    "PromptListResponse",
    "PromptResponse",
    "PromptVersionCreateRequest",
]
