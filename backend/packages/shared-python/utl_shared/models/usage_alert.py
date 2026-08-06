"""Per-tenant cost/token threshold alerts.

Threshold is a monthly USD amount. The scheduled cost-rollup job checks each
enabled alert against the current month's spend and fires once per period (tracked
by `last_fired_at`).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk


class UsageAlert(Base, TenantMixin, TimestampMixin):
    __tablename__ = "usage_alerts"

    id: Mapped[Any] = uuid_pk()
    threshold_usd: Mapped[Any] = mapped_column(Numeric(12, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    target: Mapped[str] = mapped_column(String(512), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    last_fired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


__all__ = ["UsageAlert"]
