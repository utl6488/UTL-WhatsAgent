"""Pipeline state carried between LangGraph nodes.

Deliberately immutable: nodes return a copy with the fields they added. Keeps the
functional-graph pattern clean and makes debugging (`state.model_dump()`) trivial.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas import InboundMessageEnvelope


class PipelineContext(BaseModel):
    """Per-message state accumulated across graph nodes."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    correlation_id: str
    envelope: InboundMessageEnvelope

    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    dedup_hit: bool = False

    metadata: dict[str, Any] = {}


__all__ = ["PipelineContext"]
