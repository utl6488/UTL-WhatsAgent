"""Knowledge-base document + chunk mirror.

`kb_documents` is the logical uploaded artifact — file or URL. `kb_chunks` mirrors the
per-chunk metadata that also lives as vectors in Qdrant. Keeping a Postgres mirror
gives us: (1) reindex without re-embedding, (2) integrity checks against Qdrant, and
(3) tenant-scoped audit + deletion cascade.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk
from utl_shared.models.enums import (
    KB_DOCUMENT_STATUS_ENUM,
    KB_SOURCE_TYPE_ENUM,
    KbDocumentStatus,
    KbSourceType,
)


class KbDocument(Base, TenantMixin, TimestampMixin):
    """One uploaded / fetched knowledge artifact.

    Uniqueness on `(company_id, content_sha256)` short-circuits identical re-uploads:
    the API returns the existing row instead of re-indexing.
    """

    __tablename__ = "kb_documents"
    __table_args__ = (
        UniqueConstraint("company_id", "content_sha256", name="uq_kb_documents_company_content"),
    )

    id: Mapped[Any] = uuid_pk()
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source_type: Mapped[KbSourceType] = mapped_column(
        SAEnum(
            KbSourceType,
            name=KB_SOURCE_TYPE_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
    )
    source_uri: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    object_key: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[KbDocumentStatus] = mapped_column(
        SAEnum(
            KbDocumentStatus,
            name=KB_DOCUMENT_STATUS_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=KbDocumentStatus.PENDING,
        server_default=KbDocumentStatus.PENDING.value,
        index=True,
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KbChunk(Base, TenantMixin):
    """One chunk within a document. Vector lives in Qdrant under `qdrant_point_id`."""

    __tablename__ = "kb_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_kb_chunks_document_index"),
    )

    id: Mapped[Any] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("kb_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    qdrant_point_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


__all__ = ["KbChunk", "KbDocument"]
