"""Billing plan catalog.

`billing_plans` is a small, global (not tenant-scoped) reference table. Rows are seeded
via a data migration (see `migrations/versions/0002_seed_reference_data.py`) so every tenant
can be attached to a valid plan from day one.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TimestampMixin, uuid_pk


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


__all__ = ["BillingPlan"]
