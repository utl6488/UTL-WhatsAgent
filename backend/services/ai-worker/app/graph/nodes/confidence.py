"""confidence — score the LLM reply so downstream can decide on handoff.

MVP heuristic (Phase 11) — cheap, deterministic, no extra LLM call:

* +0.5 baseline for having produced any text at all.
* +0.3 when the reply length is at least 40 characters (short replies often mean the
  model dropped out).
* +0.1 when retrieval returned at least one KB chunk.
* -0.6 when the reply matches known refusal phrases (case-insensitive substring):
  "i don't know", "i'm not sure", "i cannot", "i can't", "unable to", "please contact",
  "connect with an agent", "human agent".

Final score is clamped to `[0.0, 1.0]`. The `human_handoff` node consults
`AiConfig.confidence_threshold` — the caller supplies the threshold, not this node,
so tests can force low confidence by monkey-patching the heuristic's outputs.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.graph.context import PipelineContext

REFUSAL_PHRASES: tuple[str, ...] = (
    "i don't know",
    "i do not know",
    "i'm not sure",
    "i am not sure",
    "i cannot",
    "i can't",
    "unable to",
    "please contact",
    "connect with an agent",
    "human agent",
)


def score_reply(*, reply_text: str | None, retrieved_chunks: int) -> float:
    if not reply_text:
        return 0.0
    text = reply_text.strip().lower()
    if not text:
        return 0.0

    score = 0.5
    if len(text) >= 40:
        score += 0.3
    if retrieved_chunks > 0:
        score += 0.1
    if any(phrase in text for phrase in REFUSAL_PHRASES):
        score -= 0.6

    return max(0.0, min(1.0, score))


async def confidence(ctx: PipelineContext, *, session: AsyncSession) -> PipelineContext:
    # Cached replies retain the score they were originally written with (or 1.0 by
    # default) — no need to re-score identical outputs.
    if ctx.cache_hit:
        return ctx.model_copy(update={"confidence_score": 1.0})

    score = score_reply(reply_text=ctx.reply_text, retrieved_chunks=len(ctx.retrieved_chunks))
    return ctx.model_copy(update={"confidence_score": score})


__all__ = ["REFUSAL_PHRASES", "confidence", "score_reply"]
