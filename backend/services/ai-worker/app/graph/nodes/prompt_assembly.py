"""prompt_assembly — render the system message + user turn from the active prompt.

Phase 10 adds two optional context sections:

* `ctx.recent_turns_context` — the last few chat turns from Redis (multi-turn
  coherence).
* `ctx.summary_context` — the long-term rolling summary the summarizer node
  maintains on `conversations.summary`.

Both slot into the system message so downstream nodes and the LLM router don't
have to know about them individually.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import get_or_create_default_ai_config, load_active_prompt
from app.graph.context import PipelineContext, RetrievedChunkView


def _render_context_block(chunks: list[RetrievedChunkView]) -> str:
    if not chunks:
        return "No relevant knowledge-base excerpts were retrieved."
    lines: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        title = chunk.title or "Untitled"
        lines.append(f"[{i}] {title}\n{chunk.text.strip()}")
    return "\n\n".join(lines)


async def prompt_assembly(ctx: PipelineContext, *, session: AsyncSession) -> PipelineContext:
    user_text = (ctx.envelope.message.text or "").strip()

    config = await get_or_create_default_ai_config(session, ctx.envelope.company_id)
    prompt = await load_active_prompt(session, config)

    context_block = _render_context_block(ctx.retrieved_chunks)
    sections: list[str] = [prompt.system_message]
    if ctx.summary_context:
        sections.append(f"Conversation summary so far:\n{ctx.summary_context}")
    if ctx.recent_turns_context:
        sections.append(f"Recent turns (oldest first):\n{ctx.recent_turns_context}")
    sections.append(f"Knowledge base context:\n{context_block}")

    system_message = "\n\n".join(sections)
    user_message = user_text or "(customer sent a non-text message)"

    return ctx.model_copy(
        update={
            "system_prompt": system_message,
            "user_prompt": user_message,
        }
    )


__all__ = ["prompt_assembly"]
