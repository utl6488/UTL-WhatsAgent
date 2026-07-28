"""subscriptions, invoices, usage rollup tables (Phase 12)

Revision ID: 0011_billing_and_analytics
Revises: 0010_handoff_config
Create Date: 2026-07-28 00:00:00

Phase 12 introduces per-tenant subscriptions, historical invoices, and pre-aggregated
usage rollups (daily + monthly). We backfill a `free`-plan `subscriptions` row for every
existing company so the plan-based limit checks introduced in this phase never see a
tenant without a plan.

Rollups are plain tables, not materialized views, because tests run on aiosqlite where
MVs don't exist. The `refresh_*_rollup` helpers upsert idempotently either way.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_billing_and_analytics"
down_revision: str | None = "0010_handoff_config"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- subscriptions ------------------------------------------------------
    op.create_table(
        "subscriptions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'active'")
        ),
        sa.Column(
            "current_period_start",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_ref", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subscriptions"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_subscriptions_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["billing_plans.id"],
            name="fk_subscriptions_plan_id_billing_plans",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_subscriptions_company_id", "subscriptions", ["company_id"])
    op.create_index(
        "ix_subscriptions_company_status", "subscriptions", ["company_id", "status"]
    )
    # At most one active subscription per tenant. Partial unique index — Postgres native;
    # tests use the ORM without touching Alembic so aiosqlite is unaffected.
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX uq_subscriptions_company_active "
            "ON subscriptions (company_id) WHERE status = 'active'"
        )
    )

    # ---- invoices -----------------------------------------------------------
    op.create_table(
        "invoices",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("plan_code", sa.String(length=64), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'issued'")
        ),
        sa.Column(
            "subtotal_usd_cents", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "line_items", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_ref", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invoices"),
        sa.UniqueConstraint(
            "company_id",
            "period_start",
            "period_end",
            name="uq_invoices_company_period",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_invoices_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["subscriptions.id"],
            name="fk_invoices_subscription_id_subscriptions",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_invoices_company_id", "invoices", ["company_id"])

    # ---- usage_daily_rollup -------------------------------------------------
    op.create_table(
        "usage_daily_rollup",
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("messages_in", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("messages_out", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "conversations_opened", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "conversations_resolved", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("handoff_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("llm_calls", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "llm_cost_usd", sa.Numeric(12, 6), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("company_id", "day", name="pk_usage_daily_rollup"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_usage_daily_rollup_company_id_companies",
            ondelete="CASCADE",
        ),
    )
    # Composite PK covers left-anchored (company_id, day) — no extra index needed.

    # ---- usage_monthly_rollup ----------------------------------------------
    op.create_table(
        "usage_monthly_rollup",
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        # 'YYYY-MM' string keeps queries + tests dialect-portable; Postgres date_trunc
        # produces a timestamp so we string-format instead.
        sa.Column("year_month", sa.String(length=7), nullable=False),
        sa.Column("messages_in", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("messages_out", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "conversations_opened", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "conversations_resolved", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("handoff_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("llm_calls", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "llm_cost_usd", sa.Numeric(12, 6), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint(
            "company_id", "year_month", name="pk_usage_monthly_rollup"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_usage_monthly_rollup_company_id_companies",
            ondelete="CASCADE",
        ),
    )

    # ---- backfill: give every existing tenant a free-plan subscription -----
    # Uses `NOT EXISTS` guard so the migration is safe to re-run against a DB where
    # subscriptions were seeded some other way.
    op.execute(
        sa.text(
            """
            INSERT INTO subscriptions
                (company_id, plan_id, status, current_period_start, current_period_end)
            SELECT
                c.id,
                (SELECT id FROM billing_plans WHERE code = 'free'),
                'active',
                date_trunc('month', now()),
                (date_trunc('month', now()) + INTERVAL '1 month')
            FROM companies c
            WHERE NOT EXISTS (
                SELECT 1 FROM subscriptions s
                WHERE s.company_id = c.id AND s.status = 'active'
            )
            """
        )
    )


def downgrade() -> None:
    op.drop_table("usage_monthly_rollup")
    op.drop_table("usage_daily_rollup")
    op.drop_index("ix_invoices_company_id", table_name="invoices")
    op.drop_table("invoices")
    op.execute(sa.text("DROP INDEX IF EXISTS uq_subscriptions_company_active"))
    op.drop_index("ix_subscriptions_company_status", table_name="subscriptions")
    op.drop_index("ix_subscriptions_company_id", table_name="subscriptions")
    op.drop_table("subscriptions")
