"""ai_configs + prompts

Revision ID: 0007_ai_configs_prompts
Revises: 0006_kb_documents_chunks
Create Date: 2026-07-27 00:00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_ai_configs_prompts"
down_revision: str | None = "0006_kb_documents_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "prompts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("system_message", sa.Text(), nullable=False),
        sa.Column("user_template", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_prompts"),
        sa.UniqueConstraint(
            "company_id", "name", "version", name="uq_prompts_company_name_version"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_prompts_company_id_companies",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_prompts_company_id", "prompts", ["company_id"])

    op.create_table(
        "ai_configs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "default_provider",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'openai'"),
        ),
        sa.Column(
            "default_model",
            sa.String(length=128),
            nullable=False,
            server_default=sa.text("'gpt-4o-mini'"),
        ),
        sa.Column(
            "fallback_chain",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "temperature",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.3"),
        ),
        sa.Column(
            "max_output_tokens",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("512"),
        ),
        sa.Column(
            "embedding_model",
            sa.String(length=128),
            nullable=False,
            server_default=sa.text("'text-embedding-3-small'"),
        ),
        sa.Column(
            "retrieval_top_k",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("4"),
        ),
        sa.Column(
            "retrieval_min_score",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.0"),
        ),
        sa.Column("active_prompt_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "settings",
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
        sa.PrimaryKeyConstraint("id", name="pk_ai_configs"),
        sa.UniqueConstraint("company_id", name="uq_ai_configs_company_id"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_ai_configs_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["active_prompt_id"],
            ["prompts.id"],
            name="fk_ai_configs_active_prompt_id_prompts",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_ai_configs_company_id", "ai_configs", ["company_id"])

    # Seed a default prompt + ai_config for every existing company so the pipeline has
    # something to render on turn 1 without a bootstrap round-trip. New companies get
    # the same defaults lazily via `get_or_create_default_ai_config`.
    default_system_message = (
        "You are a friendly, concise customer support assistant for a business on WhatsApp. "
        "Answer the customer's question using ONLY the provided knowledge-base context when it is "
        "relevant. If the context does not contain the answer, say you don't know and offer to "
        "connect them with a human agent. Keep replies under 4 short sentences unless the user "
        "explicitly asks for detail. Always reply in the same language the customer wrote in."
    )
    op.execute(
        sa.text(
            """
            INSERT INTO prompts (company_id, name, version, system_message, published_at)
            SELECT c.id, 'default_assistant', 1, :msg, now()
              FROM companies c
             WHERE NOT EXISTS (
                 SELECT 1 FROM prompts p
                  WHERE p.company_id = c.id AND p.name = 'default_assistant'
             )
            """
        ).bindparams(msg=default_system_message)
    )
    op.execute(
        sa.text(
            """
            INSERT INTO ai_configs (company_id, active_prompt_id)
            SELECT c.id, (
                       SELECT id FROM prompts
                        WHERE company_id = c.id AND name = 'default_assistant'
                        ORDER BY version DESC LIMIT 1
                   )
              FROM companies c
             WHERE NOT EXISTS (
                 SELECT 1 FROM ai_configs ac WHERE ac.company_id = c.id
             )
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_ai_configs_company_id", table_name="ai_configs")
    op.drop_table("ai_configs")
    op.drop_index("ix_prompts_company_id", table_name="prompts")
    op.drop_table("prompts")
