"""memory_hydrate — pull recent-turn context + long summary into the pipeline.

The prompt-assembly node consumes `ctx.recent_turns_context` and `ctx.summary_context`.
When both are unset it falls back to the Phase-8 shape (no memory).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Conversation
from utl_shared.observability import get_logger

from app.graph.context import PipelineContext
from app.memory.short_term import ShortTermMemory, TurnRecord

_log = get_logger(__name__)


async def memory_hydrate(
    ctx: PipelineContext,
    *,
    session: AsyncSession,
    short_term: ShortTermMemory,
) -> PipelineContext:
    if ctx.conversation_id is None:
        return ctx

    recent = await short_term.recent(ctx.conversation_id, session=session, hydrate_if_empty=True)
    # Drop the current inbound turn from the context we build for the LLM — it will
    # arrive as the user_prompt anyway; we only want prior turns as background.
    prior = [t for t in recent if not _is_current_turn(t, ctx)]
    recent_block = _format_recent(prior)

    conv = (
        await session.scalars(
            select(Conversation)
            .where(Conversation.id == ctx.conversation_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    summary = (conv.summary or "").strip() if conv is not None else ""

    return ctx.model_copy(
        update={
            "recent_turns_context": recent_block or None,
            "summary_context": summary or None,
        }
    )


def _is_current_turn(record: TurnRecord, ctx: PipelineContext) -> bool:
    if record.role != "user":
        return False
    incoming = (ctx.envelope.message.text or "").strip()
    return record.text.strip() == incoming


def _format_recent(records: list[TurnRecord]) -> str:
    if not records:
        return ""
    lines: list[str] = []
    for r in records[-8:]:  # bounded — full window already lives in ctx.metadata if needed
        lines.append(f"{r.role}: {r.text.strip()}")
    return "\n".join(lines)


__all__ = ["memory_hydrate"]
