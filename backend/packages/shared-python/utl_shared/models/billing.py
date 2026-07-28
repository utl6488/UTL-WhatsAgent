"""Billing plan catalog + per-tenant subscriptions, invoices, and usage rollups.

`billing_plans` is a small, global (not tenant-scoped) reference table. Rows are seeded
via a data migration (see `migrations/versions/0002_seed_reference_data.py`) so every tenant
can be attached to a valid plan from day one.

Phase 12 additions:

* `Subscription` — a tenant x plan link with an active period; the scheduled invoice job
  reads the plan_id here to snapshot pricing on the invoice.
* `Invoice` — one row per (company, period). Rows-only (no PDF/Stripe wiring yet — that
  lands post-Phase 12 per PLAN §35 Phase E).
* `UsageDailyRollup` / `UsageMonthlyRollup` — pre-aggregated counters powering the
  analytics dashboards and the monthly invoice. Rollup tables instead of materialized
  views so aiosqlite-backed tests can create the same schema as prod.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk


class BillingPlan(Base, TimestampMixin):
    """Static catalog row describing a tier: price + limits + feature flags."""

    __tablename__ = "billing_plans"

    id: Mapped[Any] = uuid_pk()
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    price_usd_month: Mapped[Any] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    limits: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    features: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="{}", default=dict
    )


class Subscription(Base, TenantMixin, TimestampMixin):
    """Which plan a tenant is currently on, and the active billing period.

    A tenant has at most one active row (enforced by partial unique index in the
    migration). Plan changes upsert this row and stamp the new `current_period_*`.
    """

    __tablename__ = "subscriptions"
    __table_args__ = (
        Index("ix_subscriptions_company_status", "company_id", "status"),
    )

    id: Mapped[Any] = uuid_pk()
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("billing_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default="active"
    )
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Reserved for future Stripe/etc integration — kept nullable so today's rows don't
    # need it and the column doesn't require a data backfill later.
    external_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Invoice(Base, TenantMixin, TimestampMixin):
    """One invoice per (company, billing period). Rows-only in Phase 12."""

    __tablename__ = "invoices"
    __table_args__ = (
        Index(
            "uq_invoices_company_period",
            "company_id",
            "period_start",
            "period_end",
            unique=True,
        ),
    )

    id: Mapped[Any] = uuid_pk()
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    plan_code: Mapped[str] = mapped_column(String(64), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="issued", server_default="issued"
    )
    subtotal_usd_cents: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    line_items: Mapped[list[dict[str, Any]]] = mapped_column(
        jsonb_type(), nullable=False, server_default="[]", default=list
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)


class UsageDailyRollup(Base, TenantMixin):
    """One row per (tenant, day). Refreshed idempotently by the scheduler."""

    __tablename__ = "usage_daily_rollup"
    __table_args__ = (PrimaryKeyConstraint("company_id", "day"),)

    day: Mapped[date] = mapped_column(Date, nullable=False)
    messages_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    messages_out: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    conversations_opened: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    conversations_resolved: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    handoff_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    llm_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    llm_cost_usd: Mapped[Any] = mapped_column(
        Numeric(12, 6), nullable=False, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class UsageMonthlyRollup(Base, TenantMixin):
    """One row per (tenant, YYYY-MM). Drives the invoice generator + billing/usage API."""

    __tablename__ = "usage_monthly_rollup"
    __table_args__ = (PrimaryKeyConstraint("company_id", "year_month"),)

    year_month: Mapped[str] = mapped_column(String(7), nullable=False)
    messages_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    messages_out: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    conversations_opened: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    conversations_resolved: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    handoff_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    llm_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    llm_cost_usd: Mapped[Any] = mapped_column(
        Numeric(12, 6), nullable=False, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


__all__ = [
    "BillingPlan",
    "Invoice",
    "Subscription",
    "UsageDailyRollup",
    "UsageMonthlyRollup",
]
