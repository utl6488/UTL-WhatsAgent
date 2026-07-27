"""Per-call LLM usage ledger.

Every completion the router serves writes exactly one row so we can:
* charge tenants at month end (Phase 12 aggregates roll up from here),
* answer "how much did model X cost last week?" via `/analytics/llm-cost`,
* enforce the tenant's `budget_usd_month` cap via a Redis counter refreshed from this
  table at boot / on cache miss.

Table is Postgres-partitioned by `created_at` month (migration 0008). The ORM class
here is agnostic to partitioning — SQLAlchemy inserts always hit the parent, Postgres
routes to the right child partition.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, uuid_pk


class LlmUsage(Base, TenantMixin):
    """One row per LLM completion. Append-only; never mutated in place."""

    __tablename__ = "llm_usage"
    __table_args__ = (
        Index(
            "ix_llm_usage_company_created",
            "company_id",
            "created_at",
        ),
    )

    id: Mapped[Any] = uuid_pk()

    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )

    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # 12-digit precision, 6 decimal places — enough for a fraction of a cent per row and
    # a many-thousand-dollar month before we hit precision loss.
    cost_usd: Mapped[float] = mapped_column(
        Numeric(12, 6), nullable=False, default=0, server_default="0"
    )

    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ok")
    error: Mapped[str | None] = mapped_column(String(2048), nullable=True)

    extra: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type(), nullable=False, server_default="{}", default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), primary_key=True
    )


__all__ = ["LlmUsage"]
