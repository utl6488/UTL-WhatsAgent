"""llm_usage (partitioned by month) + ai_configs.budget columns

Revision ID: 0008_llm_usage
Revises: 0007_ai_configs_prompts
Create Date: 2026-07-27 00:01:00

The table is `PARTITION BY RANGE (created_at)` on Postgres — inserts hit the parent
and Postgres routes to the correct child. We seed three months of partitions upfront
and rely on a scheduled job (Phase 12 scheduler) to keep the window rolling.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_llm_usage"
down_revision: str | None = "0007_ai_configs_prompts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


DEFAULT_BUDGET_REPLY = (
    "Thanks for your message — we're temporarily unavailable and will follow up "
    "shortly. If it's urgent, please reply with URGENT and an agent will call back."
)


def _pg_string_literal(value: str) -> str:
    """Wrap `value` as a Postgres single-quoted string literal, doubling any embedded apostrophes."""

    return "'" + value.replace("'", "''") + "'"


def _month_bounds(year: int, month: int) -> tuple[str, str, str]:
    """Return (partition_suffix, start_ts_literal, end_ts_literal) for a given month."""

    if month == 12:
        next_year, next_month = year + 1, 1
    else:
        next_year, next_month = year, month + 1
    suffix = f"{year:04d}_{month:02d}"
    start = f"{year:04d}-{month:02d}-01 00:00:00+00"
    end = f"{next_year:04d}-{next_month:02d}-01 00:00:00+00"
    return suffix, start, end


def _seed_month_partitions() -> list[tuple[str, str, str]]:
    """Cover current + next two months so ingest never blocks on missing partitions."""

    now = datetime.now(UTC)
    year, month = now.year, now.month
    out = []
    for _ in range(3):
        out.append(_month_bounds(year, month))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return out


def upgrade() -> None:
    op.add_column(
        "ai_configs",
        sa.Column(
            "budget_usd_month",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "ai_configs",
        sa.Column(
            "budget_reply_when_exceeded",
            sa.Text(),
            nullable=False,
            server_default=sa.text(_pg_string_literal(DEFAULT_BUDGET_REPLY)),
        ),
    )

    # Parent partitioned table. We can't use `op.create_table` for this because Alembic
    # doesn't emit PARTITION BY — hand-roll the DDL.
    op.execute(
        sa.text(
            """
            CREATE TABLE llm_usage (
                id UUID NOT NULL DEFAULT gen_random_uuid(),
                company_id UUID NOT NULL,
                conversation_id UUID NULL,
                message_id UUID NULL,
                provider VARCHAR(64) NOT NULL,
                model VARCHAR(128) NOT NULL,
                request_id VARCHAR(128) NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                cost_usd NUMERIC(12, 6) NOT NULL DEFAULT 0,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                status VARCHAR(32) NOT NULL DEFAULT 'ok',
                error VARCHAR(2048) NULL,
                metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                CONSTRAINT pk_llm_usage PRIMARY KEY (id, created_at),
                CONSTRAINT fk_llm_usage_company_id_companies
                    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
                CONSTRAINT fk_llm_usage_conversation_id_conversations
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE SET NULL,
                CONSTRAINT fk_llm_usage_message_id_messages
                    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE SET NULL
            ) PARTITION BY RANGE (created_at)
            """
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_llm_usage_company_created ON llm_usage (company_id, created_at)"
        )
    )
    op.execute(sa.text("CREATE INDEX ix_llm_usage_company_id ON llm_usage (company_id)"))

    # Seed monthly partitions so the pipeline can insert immediately after deploy.
    for suffix, start, end in _seed_month_partitions():
        op.execute(
            sa.text(
                f"""
                CREATE TABLE IF NOT EXISTS llm_usage_{suffix}
                PARTITION OF llm_usage FOR VALUES FROM ('{start}') TO ('{end}')
                """
            )
        )


def downgrade() -> None:
    # Drop child partitions we seeded (idempotent order — parent drop cascades anyway).
    for suffix, _, _ in _seed_month_partitions():
        op.execute(sa.text(f"DROP TABLE IF EXISTS llm_usage_{suffix}"))
    op.execute(sa.text("DROP TABLE IF EXISTS llm_usage"))

    op.drop_column("ai_configs", "budget_reply_when_exceeded")
    op.drop_column("ai_configs", "budget_usd_month")


# `postgresql` is imported for parity with sibling migrations even though this one uses
# raw DDL; retaining the import keeps future column-append additions cheap.
_ = postgresql
