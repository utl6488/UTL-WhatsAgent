"""Semantic response cache mirror.

Runtime lookups hit Redis (exact match) or Qdrant (semantic near-match). This table
is the durable mirror we rebuild both from on cold start, and — more importantly —
the source of truth we scan when a cache invalidation event fires (KB change, prompt
publish, tenant reset).

Cache scope: every entry is bound to a `(company_id, prompt_id, prompt_version)`
tuple. Publishing a new prompt version leaves old entries untouched but stops future
hits from matching them — the invalidation job drops them lazily.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk


class SemanticCacheEntry(Base, TenantMixin, TimestampMixin):
    """One cached (query, reply) tuple bound to a specific prompt version."""

    __tablename__ = "semantic_cache"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "prompt_id",
            "prompt_version",
            "query_hash",
            name="uq_semantic_cache_scope_hash",
        ),
    )

    id: Mapped[Any] = uuid_pk()

    prompt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prompts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    prompt_version: Mapped[int] = mapped_column(Integer, nullable=False)

    query_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)

    # Optional: point id in the tenant's semcache Qdrant collection (semantic search).
    qdrant_point_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    reply_text: Mapped[str] = mapped_column(Text, nullable=False)
    reply_model: Mapped[str] = mapped_column(String(128), nullable=False)
    reply_provider: Mapped[str] = mapped_column(String(64), nullable=False)

    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(
        Numeric(12, 6), nullable=False, default=0, server_default="0"
    )

    hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_hit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    extra: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type(), nullable=False, server_default="{}", default=dict
    )


__all__ = ["SemanticCacheEntry"]
