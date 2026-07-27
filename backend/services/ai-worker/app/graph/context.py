"""Pipeline state carried between LangGraph nodes.

Deliberately immutable: nodes return a copy with the fields they added. Keeps the
functional-graph pattern clean and makes debugging (`state.model_dump()`) trivial.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import InboundMessageEnvelope


class RetrievedChunkView(BaseModel):
    """Trimmed projection of `utl_shared.rag.RetrievedChunk` — pipeline-safe (no dataclass)."""

    point_id: str
    score: float
    text: str
    title: str | None = None
    document_id: str | None = None
    chunk_index: int | None = None


class PipelineContext(BaseModel):
    """Per-message state accumulated across graph nodes."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    correlation_id: str
    envelope: InboundMessageEnvelope

    # persist_inbound
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    dedup_hit: bool = False

    # language_detect
    language: str | None = None

    # retrieval
    retrieved_chunks: list[RetrievedChunkView] = Field(default_factory=list)

    # prompt_assembly
    system_prompt: str | None = None
    user_prompt: str | None = None

    # llm_call
    reply_text: str | None = None
    reply_model: str | None = None
    reply_provider: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0

    # publish_outbound
    assistant_message_id: uuid.UUID | None = None
    outbound_published: bool = False

    # semantic cache
    cache_hit: bool = False
    cache_matched_via: str | None = None
    cache_entry_id: uuid.UUID | None = None

    # conversation memory
    recent_turns_context: str | None = None
    summary_context: str | None = None

    # confidence / handoff (Phase 11)
    confidence_score: float | None = None
    handoff_triggered: bool = False
    handoff_assigned_agent_id: uuid.UUID | None = None

    metadata: dict[str, Any] = Field(default_factory=dict)


__all__ = ["PipelineContext", "RetrievedChunkView"]
