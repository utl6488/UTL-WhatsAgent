"""conversations, messages, message_attachments

Revision ID: 0005_conversations_messages
Revises: 0004_whatsapp_accounts
Create Date: 2026-07-26 00:00:04

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_conversations_messages"
down_revision: str | None = "0004_whatsapp_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CONVERSATION_STATUS_VALUES = ("bot", "handoff_pending", "human", "closed")
MESSAGE_DIRECTION_VALUES = ("inbound", "outbound")
MESSAGE_SENDER_TYPE_VALUES = ("customer", "bot", "agent", "system")
MESSAGE_STATUS_VALUES = ("received", "queued", "sent", "delivered", "read", "failed")
MESSAGE_CONTENT_TYPE_VALUES = (
    "text",
    "image",
    "audio",
    "video",
    "document",
    "sticker",
    "interactive",
    "button",
    "location",
    "reaction",
    "contacts",
    "unknown",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name, values in (
        ("conversation_status", CONVERSATION_STATUS_VALUES),
        ("message_direction", MESSAGE_DIRECTION_VALUES),
        ("message_sender_type", MESSAGE_SENDER_TYPE_VALUES),
        ("message_status", MESSAGE_STATUS_VALUES),
        ("message_content_type", MESSAGE_CONTENT_TYPE_VALUES),
    ):
        postgresql.ENUM(*values, name=name, create_type=False).create(bind, checkfirst=True)

    # ---- conversations ---------------------------------------------------
    op.create_table(
        "conversations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("whatsapp_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contact_wa_id", sa.String(length=64), nullable=False),
        sa.Column("contact_name", sa.String(length=255), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(name="conversation_status", create_type=False),
            nullable=False,
            server_default=sa.text("'bot'::conversation_status"),
        ),
        sa.Column("assigned_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column(
            "settings",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_conversations_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["whatsapp_account_id"],
            ["whatsapp_accounts.id"],
            name="fk_conversations_whatsapp_account_id_whatsapp_accounts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_agent_id"],
            ["users.id"],
            name="fk_conversations_assigned_agent_id_users",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_conversations_company_id", "conversations", ["company_id"])
    op.create_index(
        "ix_conversations_company_last_message",
        "conversations",
        ["company_id", "last_message_at"],
    )
    # Fast lookup: reconciling an incoming WhatsApp message to its conversation row.
    op.create_index(
        "ix_conversations_account_contact",
        "conversations",
        ["whatsapp_account_id", "contact_wa_id"],
    )
    # One live conversation per (account, contact) — closed rows can accumulate.
    op.execute(
        "CREATE UNIQUE INDEX uq_conversations_open_per_contact "
        "ON conversations (whatsapp_account_id, contact_wa_id) "
        "WHERE status <> 'closed'"
    )

    # ---- messages --------------------------------------------------------
    op.create_table(
        "messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("wamid", sa.String(length=255), nullable=False),
        sa.Column(
            "direction",
            postgresql.ENUM(name="message_direction", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "sender_type",
            postgresql.ENUM(name="message_sender_type", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "content_type",
            postgresql.ENUM(name="message_content_type", create_type=False),
            nullable=False,
            server_default=sa.text("'text'::message_content_type"),
        ),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "status",
            postgresql.ENUM(name="message_status", create_type=False),
            nullable=False,
            server_default=sa.text("'received'::message_status"),
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", postgresql.JSONB, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
        sa.UniqueConstraint("wamid", name="uq_messages_wamid"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_messages_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_messages_conversation_id_conversations",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_messages_company_id", "messages", ["company_id"])
    op.create_index(
        "ix_messages_company_conv_created",
        "messages",
        ["company_id", "conversation_id", "created_at"],
    )
    op.create_index(
        "ix_messages_failed",
        "messages",
        ["company_id"],
        postgresql_where=sa.text("status = 'failed'"),
    )

    # ---- message_attachments --------------------------------------------
    op.create_table(
        "message_attachments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("object_key", sa.String(length=1024), nullable=True),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_message_attachments"),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name="fk_message_attachments_message_id_messages",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_message_attachments_message_id",
        "message_attachments",
        ["message_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_message_attachments_message_id", table_name="message_attachments")
    op.drop_table("message_attachments")
    op.drop_index("ix_messages_failed", table_name="messages")
    op.drop_index("ix_messages_company_conv_created", table_name="messages")
    op.drop_index("ix_messages_company_id", table_name="messages")
    op.drop_table("messages")
    op.execute("DROP INDEX IF EXISTS uq_conversations_open_per_contact")
    op.drop_index("ix_conversations_account_contact", table_name="conversations")
    op.drop_index("ix_conversations_company_last_message", table_name="conversations")
    op.drop_index("ix_conversations_company_id", table_name="conversations")
    op.drop_table("conversations")

    for enum_name in (
        "message_content_type",
        "message_status",
        "message_sender_type",
        "message_direction",
        "conversation_status",
    ):
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
