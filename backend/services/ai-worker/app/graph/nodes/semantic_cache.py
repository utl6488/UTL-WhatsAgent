"""semantic_cache_check + semantic_cache_write nodes.

`semantic_cache_check` runs after prompt selection but before the LLM call. On a
hit it populates the ctx reply fields directly, letting the pipeline skip
`prompt_assembly` + `llm_call` entirely (build_graph guards on `ctx.cache_hit`).

`semantic_cache_write` runs after a successful LLM call and stores the tuple so the
next identical (or near-identical) question replies from cache.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.observability import get_logger

from app.ai import get_or_create_default_ai_config, load_active_prompt
from app.cache.semantic import SemanticCache
from app.graph.context import PipelineContext

_log = get_logger(__name__)


async def semantic_cache_check(
    ctx: PipelineContext, *, session: AsyncSession, cache: SemanticCache
) -> PipelineContext:
    text = (ctx.envelope.message.text or "").strip()
    if not text:
        return ctx

    config = await get_or_create_default_ai_config(session, ctx.envelope.company_id)
    prompt = await load_active_prompt(session, config)

    hit = await cache.lookup(
        session,
        company_id=ctx.envelope.company_id,
        prompt_id=prompt.id,
        prompt_version=prompt.version,
        query_text=text,
    )
    if hit is None:
        return ctx

    _log.info(
        "semcache.hit",
        correlation_id=ctx.correlation_id,
        company_id=str(ctx.envelope.company_id),
        prompt_id=str(prompt.id),
        prompt_version=prompt.version,
        matched_via=hit.matched_via,
        score=hit.score,
    )
    return ctx.model_copy(
        update={
            "cache_hit": True,
            "cache_matched_via": hit.matched_via,
            "cache_entry_id": hit.entry_id,
            "reply_text": hit.reply_text,
            "reply_model": hit.model,
            "reply_provider": hit.provider,
            "prompt_tokens": hit.prompt_tokens,
            "completion_tokens": hit.completion_tokens,
        }
    )


async def semantic_cache_write(
    ctx: PipelineContext, *, session: AsyncSession, cache: SemanticCache
) -> PipelineContext:
    text = (ctx.envelope.message.text or "").strip()
    if not text or ctx.cache_hit or not ctx.reply_text:
        return ctx

    config = await get_or_create_default_ai_config(session, ctx.envelope.company_id)
    prompt = await load_active_prompt(session, config)

    # Cost cannot be recovered from the LLMResult here (router owns it); pass zero and
    # rely on the llm_usage table for real spend accounting. The semcache cost column
    # is a coarse hint for analytics, not the source of truth.
    await cache.write(
        session,
        company_id=ctx.envelope.company_id,
        prompt_id=prompt.id,
        prompt_version=prompt.version,
        query_text=text,
        reply_text=ctx.reply_text,
        model=ctx.reply_model or "unknown",
        provider=ctx.reply_provider or "unknown",
        prompt_tokens=ctx.prompt_tokens,
        completion_tokens=ctx.completion_tokens,
        cost_usd=Decimal(0),
    )
    return ctx


__all__ = ["semantic_cache_check", "semantic_cache_write"]
