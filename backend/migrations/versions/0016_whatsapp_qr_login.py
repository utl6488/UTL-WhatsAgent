"""whatsapp qr login — channel_type + qr credentials/keys/sessions

Revision ID: 0016_whatsapp_qr_login
Revises: 0015_system_admin_permission
Create Date: 2026-08-06 00:00:04

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0016_whatsapp_qr_login"
down_revision: str | None = "0015_system_admin_permission"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CHANNEL_TYPES = ("cloud_api", "qr_web")
_SESSION_STATUSES = (
    "pending",
    "awaiting_scan",
    "pairing",
    "connected",
    "disconnected",
    "logged_out",
    "error",
)


def upgrade() -> None:
    # -- whatsapp_accounts: add channel + qr metadata columns -----------------
    # Existing rows are all Cloud API — server_default backfills them safely.
    op.add_column(
        "whatsapp_accounts",
        sa.Column(
            "channel_type",
            sa.String(length=32),
            nullable=False,
            server_default="cloud_api",
        ),
    )
    op.add_column(
        "whatsapp_accounts",
        sa.Column("qr_paired_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "whatsapp_accounts",
        sa.Column("qr_last_disconnect_reason", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "whatsapp_accounts",
        sa.Column("qr_pod_owner", sa.String(length=128), nullable=True),
    )
    op.create_check_constraint(
        "ck_whatsapp_accounts_channel_type",
        "whatsapp_accounts",
        "channel_type IN (" + ", ".join(f"'{t}'" for t in _CHANNEL_TYPES) + ")",
    )

    # -- wa_qr_credentials: one row per QR-paired account ---------------------
    op.create_table(
        "wa_qr_credentials",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("whatsapp_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("creds_encrypted", sa.LargeBinary(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_wa_qr_credentials"),
        sa.UniqueConstraint(
            "whatsapp_account_id", name="uq_wa_qr_credentials_whatsapp_account_id"
        ),
        sa.ForeignKeyConstraint(
            ["whatsapp_account_id"],
            ["whatsapp_accounts.id"],
            name="fk_wa_qr_credentials_whatsapp_account_id_whatsapp_accounts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_wa_qr_credentials_company_id_companies",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_wa_qr_credentials_company_id",
        "wa_qr_credentials",
        ["company_id"],
    )

    # -- wa_qr_keys: many rows per account, composite pk on (account,type,id) --
    op.create_table(
        "wa_qr_keys",
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("whatsapp_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key_type", sa.String(length=64), nullable=False),
        sa.Column("key_id", sa.String(length=255), nullable=False),
        sa.Column("value_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "whatsapp_account_id",
            "key_type",
            "key_id",
            name="pk_wa_qr_keys",
        ),
        sa.ForeignKeyConstraint(
            ["whatsapp_account_id"],
            ["whatsapp_accounts.id"],
            name="fk_wa_qr_keys_whatsapp_account_id_whatsapp_accounts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_wa_qr_keys_company_id_companies",
            ondelete="CASCADE",
        ),
    )
    # Fast tenant-scoped delete on logout / account removal.
    op.create_index(
        "ix_wa_qr_keys_whatsapp_account_id",
        "wa_qr_keys",
        ["whatsapp_account_id"],
    )
    op.create_index(
        "ix_wa_qr_keys_company_id",
        "wa_qr_keys",
        ["company_id"],
    )

    # -- wa_qr_sessions: pairing/resumed session lifecycle --------------------
    op.create_table(
        "wa_qr_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("whatsapp_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_reason", sa.Text(), nullable=True),
        sa.Column(
            "risk_acknowledged_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.PrimaryKeyConstraint("id", name="pk_wa_qr_sessions"),
        sa.ForeignKeyConstraint(
            ["whatsapp_account_id"],
            ["whatsapp_accounts.id"],
            name="fk_wa_qr_sessions_whatsapp_account_id_whatsapp_accounts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_wa_qr_sessions_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_wa_qr_sessions_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in _SESSION_STATUSES) + ")",
            name="ck_wa_qr_sessions_status",
        ),
    )
    op.create_index(
        "ix_wa_qr_sessions_whatsapp_account_id",
        "wa_qr_sessions",
        ["whatsapp_account_id"],
    )
    # Only one live session per account. Prevents QR-refresh loops from stacking
    # session rows and confusing the pod-owner logic.
    op.execute(
        "CREATE UNIQUE INDEX uq_wa_qr_sessions_one_live "
        "ON wa_qr_sessions (whatsapp_account_id) "
        "WHERE status IN ('pending','awaiting_scan','pairing','connected')"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_wa_qr_sessions_one_live")
    op.drop_index(
        "ix_wa_qr_sessions_whatsapp_account_id", table_name="wa_qr_sessions"
    )
    op.drop_table("wa_qr_sessions")

    op.drop_index("ix_wa_qr_keys_company_id", table_name="wa_qr_keys")
    op.drop_index("ix_wa_qr_keys_whatsapp_account_id", table_name="wa_qr_keys")
    op.drop_table("wa_qr_keys")

    op.drop_index("ix_wa_qr_credentials_company_id", table_name="wa_qr_credentials")
    op.drop_table("wa_qr_credentials")

    op.drop_constraint(
        "ck_whatsapp_accounts_channel_type",
        "whatsapp_accounts",
        type_="check",
    )
    op.drop_column("whatsapp_accounts", "qr_pod_owner")
    op.drop_column("whatsapp_accounts", "qr_last_disconnect_reason")
    op.drop_column("whatsapp_accounts", "qr_paired_at")
    op.drop_column("whatsapp_accounts", "channel_type")
