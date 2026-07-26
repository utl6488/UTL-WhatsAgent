"""kb_documents + kb_chunks

Revision ID: 0006_kb_documents_chunks
Revises: 0005_conversations_messages
Create Date: 2026-07-26 00:00:05

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_kb_documents_chunks"
down_revision: str | None = "0005_conversations_messages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


KB_DOCUMENT_STATUS_VALUES = (
    "pending",
    "uploaded",
    "chunking",
    "embedding",
    "ready",
    "failed",
)
KB_SOURCE_TYPE_VALUES = ("upload", "url", "api")


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(
        *KB_DOCUMENT_STATUS_VALUES, name="kb_document_status", create_type=False
    ).create(bind, checkfirst=True)
    postgresql.ENUM(
        *KB_SOURCE_TYPE_VALUES, name="kb_source_type", create_type=False
    ).create(bind, checkfirst=True)

    op.create_table(
        "kb_documents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column(
            "source_type",
            postgresql.ENUM(name="kb_source_type", create_type=False),
            nullable=False,
        ),
        sa.Column("source_uri", sa.String(length=2048), nullable=True),
        sa.Column("object_key", sa.String(length=1024), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(name="kb_document_status", create_type=False),
            nullable=False,
            server_default=sa.text("'pending'::kb_document_status"),
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_kb_documents"),
        sa.UniqueConstraint(
            "company_id", "content_sha256", name="uq_kb_documents_company_content"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_kb_documents_company_id_companies",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_kb_documents_company_id", "kb_documents", ["company_id"])
    op.create_index("ix_kb_documents_status", "kb_documents", ["status"])

    op.create_table(
        "kb_chunks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding_model", sa.String(length=128), nullable=False),
        sa.Column("qdrant_point_id", sa.String(length=64), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_kb_chunks"),
        sa.UniqueConstraint(
            "document_id", "chunk_index", name="uq_kb_chunks_document_index"
        ),
        sa.UniqueConstraint("qdrant_point_id", name="uq_kb_chunks_qdrant_point_id"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_kb_chunks_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["kb_documents.id"],
            name="fk_kb_chunks_document_id_kb_documents",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_kb_chunks_company_id", "kb_chunks", ["company_id"])
    op.create_index("ix_kb_chunks_document_id", "kb_chunks", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_kb_chunks_document_id", table_name="kb_chunks")
    op.drop_index("ix_kb_chunks_company_id", table_name="kb_chunks")
    op.drop_table("kb_chunks")
    op.drop_index("ix_kb_documents_status", table_name="kb_documents")
    op.drop_index("ix_kb_documents_company_id", table_name="kb_documents")
    op.drop_table("kb_documents")
    op.execute("DROP TYPE IF EXISTS kb_source_type")
    op.execute("DROP TYPE IF EXISTS kb_document_status")
