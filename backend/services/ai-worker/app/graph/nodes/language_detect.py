"""language_detect — cheap ISO-639-1 guess from the user's text.

Uses `langdetect` when available (it's a soft dep); otherwise falls back to a very
crude ASCII → 'en' / non-ASCII → 'und' heuristic. The label is written back onto
`conversations.language` so later turns can hydrate context in the right locale.
Retrieval + prompt-assembly nodes may consult `ctx.language` but don't require it.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Conversation
from utl_shared.observability import get_logger

from app.graph.context import PipelineContext

_log = get_logger(__name__)


def _detect(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return "und"
    try:
        from langdetect import DetectorFactory, detect  # type: ignore[import-untyped]

        DetectorFactory.seed = 0
        return str(detect(stripped))
    except Exception:
        return "en" if stripped.isascii() else "und"


async def language_detect(ctx: PipelineContext, *, session: AsyncSession) -> PipelineContext:
    text = ctx.envelope.message.text or ""
    if not text.strip() or ctx.conversation_id is None:
        return ctx.model_copy(update={"language": ctx.language or "und"})

    lang = _detect(text)

    # Only overwrite when we actually detected something and it differs from the row.
    conv = (
        await session.scalars(
            select(Conversation)
            .where(Conversation.id == ctx.conversation_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if conv is not None and conv.language != lang and lang != "und":
        conv.language = lang

    return ctx.model_copy(update={"language": lang})


__all__ = ["language_detect"]
