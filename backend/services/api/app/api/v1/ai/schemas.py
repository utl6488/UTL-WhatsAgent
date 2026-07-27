"""DTOs for /ai/config."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AiConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    default_provider: str
    default_model: str
    fallback_chain: list[str] | dict[str, Any]
    temperature: float
    max_output_tokens: int
    embedding_model: str
    retrieval_top_k: int
    retrieval_min_score: float
    active_prompt_id: uuid.UUID | None
    budget_usd_month: Decimal
    budget_reply_when_exceeded: str
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class AiConfigUpdateRequest(BaseModel):
    default_provider: str | None = Field(default=None, min_length=1, max_length=64)
    default_model: str | None = Field(default=None, min_length=1, max_length=128)
    fallback_chain: list[str] | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_output_tokens: int | None = Field(default=None, ge=1, le=8192)
    embedding_model: str | None = Field(default=None, min_length=1, max_length=128)
    retrieval_top_k: int | None = Field(default=None, ge=1, le=32)
    retrieval_min_score: float | None = Field(default=None, ge=0.0, le=1.0)
    budget_usd_month: Decimal | None = Field(default=None, ge=0)
    budget_reply_when_exceeded: str | None = Field(default=None, min_length=1, max_length=4096)
    settings: dict[str, Any] | None = None

    @field_validator("fallback_chain")
    @classmethod
    def _validate_chain(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        if len(v) > 10:
            raise ValueError("fallback_chain has a hard cap of 10 entries")
        for entry in v:
            if not isinstance(entry, str) or "/" not in entry:
                raise ValueError(f"fallback_chain entry must be 'provider/model': {entry!r}")
        return v


__all__ = ["AiConfigResponse", "AiConfigUpdateRequest"]
