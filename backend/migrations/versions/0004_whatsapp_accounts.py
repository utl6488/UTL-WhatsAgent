"""whatsapp_accounts — registered WABA phones per tenant

Revision ID: 0004_whatsapp_accounts
Revises: 0003_invite_tokens
Create Date: 2026-07-26 00:00:03

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_whatsapp_accounts"
down_revision: str | None = "0003_invite_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "whatsapp_accounts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("phone_number_id", sa.String(length=64), nullable=False),
        sa.Column("waba_id", sa.String(length=64), nullable=False),
        sa.Column("display_phone", sa.String(length=32), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("access_token_encrypted", sa.String(length=4096), nullable=False),
        sa.Column("webhook_verify_token", sa.String(length=255), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'active'")
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_whatsapp_accounts"),
        sa.UniqueConstraint(
            "phone_number_id", name="uq_whatsapp_accounts_phone_number_id"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_whatsapp_accounts_company_id_companies",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_whatsapp_accounts_company_id", "whatsapp_accounts", ["company_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_whatsapp_accounts_company_id", table_name="whatsapp_accounts")
    op.drop_table("whatsapp_accounts")
