"""DTOs for /kb."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field
from utl_shared.models.enums import KbDocumentStatus, KbSourceType


class KbDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    source_type: KbSourceType
    source_uri: str | None
    status: KbDocumentStatus
    error: str | None
    mime_type: str | None
    size_bytes: int | None
    ready_at: datetime | None
    created_at: datetime
    updated_at: datetime


class KbDocumentListResponse(BaseModel):
    items: list[KbDocumentResponse]


class KbDocumentUploadUrlRequest(BaseModel):
    url: AnyHttpUrl
    title: str | None = Field(default=None, max_length=512)


class KbChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    text: str
    token_count: int
    embedding_model: str


class KbChunkListResponse(BaseModel):
    items: list[KbChunkResponse]


class KbSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2048)
    limit: int = Field(default=5, ge=1, le=50)


class KbSearchHit(BaseModel):
    point_id: str
    score: float
    payload: dict[str, Any]


class KbSearchResponse(BaseModel):
    items: list[KbSearchHit]
    query: str
    embedding_model: str


__all__ = [
    "KbChunkListResponse",
    "KbChunkResponse",
    "KbDocumentListResponse",
    "KbDocumentResponse",
    "KbDocumentUploadUrlRequest",
    "KbSearchHit",
    "KbSearchRequest",
    "KbSearchResponse",
]
