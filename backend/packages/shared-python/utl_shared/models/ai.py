"""AI configuration + prompt templates per tenant.

`ai_configs` holds the runtime knobs the AI worker consults on every message: which
LLM provider/model to call, temperature, max tokens, retrieval settings. One row per
company; created lazily the first time the pipeline runs for a tenant.

`prompts` holds versioned system-prompt templates. Phase 8 uses a single "default"
prompt per company. Phase 10 will grow this into a full prompt registry with
publish/rollback semantics, but the shape here already carries the metadata needed
for that.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, TenantMixin, TimestampMixin, uuid_pk


class AiConfig(Base, TenantMixin, TimestampMixin):
    """One row per company: which model to call, how to call it, retrieval knobs."""

    __tablename__ = "ai_configs"
    __table_args__ = (UniqueConstraint("company_id", name="uq_ai_configs_company_id"),)

    id: Mapped[Any] = uuid_pk()

    default_provider: Mapped[str] = mapped_column(String(64), nullable=False, default="openai")
    default_model: Mapped[str] = mapped_column(String(128), nullable=False, default="gpt-4o-mini")
    fallback_chain: Mapped[list[str] | dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="[]", default=list
    )
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.3)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=512)

    embedding_model: Mapped[str] = mapped_column(
        String(128), nullable=False, default="text-embedding-3-small"
    )
    retrieval_top_k: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    retrieval_min_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    active_prompt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prompts.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Monthly budget cap (USD). 0 means unlimited. The budget guard enforces this by
    # summing `llm_usage.cost_usd` for the current calendar month against a Redis
    # counter refreshed from Postgres on cache miss.
    budget_usd_month: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )
    budget_reply_when_exceeded: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=(
            "Thanks for your message — we're temporarily unavailable and will follow up "
            "shortly. If it's urgent, please reply with URGENT and an agent will call back."
        ),
        server_default=(
            "Thanks for your message — we're temporarily unavailable and will follow up "
            "shortly. If it's urgent, please reply with URGENT and an agent will call back."
        ),
    )

    # Handoff policy (Phase 11). `confidence_threshold` is the minimum score the
    # confidence node must produce for the bot to send its reply directly; anything at
    # or below flips the conversation to `handoff_pending` and (if handoff is enabled)
    # notifies a subscribed agent. `handoff_enabled=False` still records the low-
    # confidence signal but the bot delivers its reply as usual.
    confidence_threshold: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.4, server_default="0.4"
    )
    handoff_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    handoff_reply: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=(
            "Let me connect you with one of our team members who can help further. "
            "You'll hear from us in a moment."
        ),
        server_default=(
            "Let me connect you with one of our team members who can help further. "
            "You'll hear from us in a moment."
        ),
    )

    settings: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="{}", default=dict
    )


class Prompt(Base, TenantMixin, TimestampMixin):
    """A versioned prompt template. Phase 8 uses one default row per company."""

    __tablename__ = "prompts"
    __table_args__ = (
        UniqueConstraint("company_id", "name", "version", name="uq_prompts_company_name_version"),
    )

    id: Mapped[Any] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    system_message: Mapped[str] = mapped_column(Text, nullable=False)
    user_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type(), nullable=False, server_default="{}", default=dict
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


DEFAULT_PROMPT_NAME = "default_assistant"
DEFAULT_SYSTEM_MESSAGE = (
    "You are a friendly, concise customer support assistant for a business on WhatsApp. "
    "Answer the customer's question using ONLY the provided knowledge-base context when it is "
    "relevant. If the context does not contain the answer, say you don't know and offer to "
    "connect them with a human agent. Keep replies under 4 short sentences unless the user "
    "explicitly asks for detail. Always reply in the same language the customer wrote in."
)


__all__ = [
    "DEFAULT_PROMPT_NAME",
    "DEFAULT_SYSTEM_MESSAGE",
    "AiConfig",
    "Prompt",
]
