"""invite_tokens — pending user invitations

Revision ID: 0003_invite_tokens
Revises: 0002_seed_reference_data
Create Date: 2026-07-26 00:00:02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_invite_tokens"
down_revision: str | None = "0002_seed_reference_data"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "invite_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("hashed_token", sa.String(length=512), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invite_tokens"),
        sa.UniqueConstraint("jti", name="uq_invite_tokens_jti"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_invite_tokens_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_invite_tokens_role_id_roles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            name="fk_invite_tokens_invited_by_users",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_invite_tokens_company_id", "invite_tokens", ["company_id"])
    op.create_index("ix_invite_tokens_email", "invite_tokens", ["email"])
    # Prevent duplicate outstanding invites for the same email in the same tenant.
    op.execute(
        "CREATE UNIQUE INDEX uq_invite_tokens_open_per_email "
        "ON invite_tokens (company_id, lower(email)) "
        "WHERE accepted_at IS NULL AND revoked_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_invite_tokens_open_per_email")
    op.drop_index("ix_invite_tokens_email", table_name="invite_tokens")
    op.drop_index("ix_invite_tokens_company_id", table_name="invite_tokens")
    op.drop_table("invite_tokens")
