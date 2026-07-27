"""semantic_cache mirror + prompts.is_active shortcut

Revision ID: 0009_semantic_cache
Revises: 0008_llm_usage
Create Date: 2026-07-27 00:02:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_semantic_cache"
down_revision: str | None = "0008_llm_usage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "semantic_cache",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prompt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prompt_version", sa.Integer(), nullable=False),
        sa.Column("query_hash", sa.String(length=64), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("qdrant_point_id", sa.String(length=64), nullable=True),
        sa.Column("reply_text", sa.Text(), nullable=False),
        sa.Column("reply_model", sa.String(length=128), nullable=False),
        sa.Column("reply_provider", sa.String(length=64), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, server_default=sa.text("0")),
        sa.Column("hits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_hit_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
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
        sa.PrimaryKeyConstraint("id", name="pk_semantic_cache"),
        sa.UniqueConstraint(
            "company_id",
            "prompt_id",
            "prompt_version",
            "query_hash",
            name="uq_semantic_cache_scope_hash",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_semantic_cache_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["prompt_id"],
            ["prompts.id"],
            name="fk_semantic_cache_prompt_id_prompts",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_semantic_cache_company_id", "semantic_cache", ["company_id"])
    op.create_index("ix_semantic_cache_prompt_id", "semantic_cache", ["prompt_id"])
    op.create_index("ix_semantic_cache_query_hash", "semantic_cache", ["query_hash"])


def downgrade() -> None:
    op.drop_index("ix_semantic_cache_query_hash", table_name="semantic_cache")
    op.drop_index("ix_semantic_cache_prompt_id", table_name="semantic_cache")
    op.drop_index("ix_semantic_cache_company_id", table_name="semantic_cache")
    op.drop_table("semantic_cache")
