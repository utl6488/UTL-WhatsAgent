"""ai_configs handoff columns

Revision ID: 0010_handoff_config
Revises: 0009_semantic_cache
Create Date: 2026-07-27 00:03:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_handoff_config"
down_revision: str | None = "0009_semantic_cache"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


HANDOFF_REPLY = (
    "Let me connect you with one of our team members who can help further. "
    "You'll hear from us in a moment."
)


def _pg_string_literal(value: str) -> str:
    """Wrap `value` as a Postgres single-quoted string literal, doubling any embedded apostrophes."""

    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    op.add_column(
        "ai_configs",
        sa.Column(
            "confidence_threshold",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.4"),
        ),
    )
    op.add_column(
        "ai_configs",
        sa.Column(
            "handoff_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "ai_configs",
        sa.Column(
            "handoff_reply",
            sa.Text(),
            nullable=False,
            server_default=sa.text(_pg_string_literal(HANDOFF_REPLY)),
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_configs", "handoff_reply")
    op.drop_column("ai_configs", "handoff_enabled")
    op.drop_column("ai_configs", "confidence_threshold")
