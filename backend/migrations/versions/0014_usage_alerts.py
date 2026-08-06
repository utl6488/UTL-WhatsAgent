"""usage_alerts — per-tenant cost/token threshold alerts

Revision ID: 0014_usage_alerts
Revises: 0013_notifications
Create Date: 2026-08-06 00:00:02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0014_usage_alerts"
down_revision: str | None = "0013_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "usage_alerts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        # Threshold is expressed as a USD amount for the current month. When
        # rolling cost crosses it, the scheduler fires a notification.
        sa.Column("threshold_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("target", sa.String(length=512), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        # Fires-once bookkeeping: the scheduler should only alert once per period.
        sa.Column("last_fired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_usage_alerts"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_usage_alerts_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "method IN ('email', 'webhook')",
            name="ck_usage_alerts_method",
        ),
    )
    op.create_index("ix_usage_alerts_company_id", "usage_alerts", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_usage_alerts_company_id", table_name="usage_alerts")
    op.drop_table("usage_alerts")
