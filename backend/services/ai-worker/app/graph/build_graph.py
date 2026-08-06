"""Compose the Phase-8/9/10/11 AI pipeline.

Node order (linear with short-circuits):

    persist_inbound -> language_detect -> memory_hydrate -> semantic_cache_check
                   -> (if hit) publish_outbound + short_term.append
                   -> retrieval -> prompt_assembly -> llm_call
                   -> confidence -> (if low) human_handoff (rewrites reply_text)
                   -> semantic_cache_write -> publish_outbound -> summarizer

Short-circuits:

* `dedup_hit`  - persist_inbound saw this wamid before; skip the rest.
* Non-text     - nothing to reply with; skip retrieval/LLM.
* `cache_hit`  - semantic cache resolved the query directly; skip retrieval /
  prompt_assembly / llm_call / confidence / handoff and go straight to
  publish_outbound.
"""

from __future__ import annotations

import contextlib
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import NotificationBus, ReplyBus
from utl_shared.rag import EmbeddingClient, QdrantWrapper

from app.cache.semantic import SemanticCache
from app.graph.context import PipelineContext
from app.graph.nodes import (
    confidence,
    human_handoff,
    language_detect,
    llm_call,
    memory_hydrate,
    persist_inbound,
    prompt_assembly,
    publish_outbound,
    retrieval,
    semantic_cache_check,
    semantic_cache_write,
)
from app.handoff import AgentPresence, RoundRobinAssigner
from app.llm.router import LLMRouter
from app.memory.long_term import LongTermSummarizer
from app.memory.short_term import ShortTermMemory
from app.outbound import OutboundPublisher

Pipeline = Callable[[PipelineContext, AsyncSession], Awaitable[PipelineContext]]


def build_pipeline(
    *,
    embedder: EmbeddingClient,
    qdrant: QdrantWrapper,
    router: LLMRouter,
    outbound_publisher: OutboundPublisher,
    reply_bus: ReplyBus | None = None,
    semantic_cache: SemanticCache | None = None,
    short_term: ShortTermMemory | None = None,
    summarizer: LongTermSummarizer | None = None,
    presence: AgentPresence | None = None,
    assigner: RoundRobinAssigner | None = None,
    notification_bus: NotificationBus | None = None,
) -> Pipeline:
    """Return the fully-wired async pipeline callable."""

    async def _run(ctx: PipelineContext, session: AsyncSession) -> PipelineContext:
        ctx = await persist_inbound(ctx, session=session, notification_bus=notification_bus)
        if ctx.dedup_hit:
            return ctx

        ctx = await language_detect(ctx, session=session)

        text = (ctx.envelope.message.text or "").strip()
        if not text:
            # Nothing to answer yet (media/reaction/etc.). Persisting was the whole job.
            return ctx

        if short_term is not None:
            ctx = await memory_hydrate(ctx, session=session, short_term=short_term)

        if semantic_cache is not None:
            ctx = await semantic_cache_check(ctx, session=session, cache=semantic_cache)

        if not ctx.cache_hit:
            ctx = await retrieval(ctx, session=session, embedder=embedder, qdrant=qdrant)
            ctx = await prompt_assembly(ctx, session=session)
            ctx = await llm_call(ctx, session=session, router=router)

            # Confidence + handoff run on a fresh (non-cached, non-system) reply. Handoff
            # rewrites `reply_text` so the customer sees the tenant's polite escalation
            # message instead of a low-confidence bot answer.
            if ctx.reply_provider != "system":
                ctx = await confidence(ctx, session=session)
                if presence is not None and assigner is not None:
                    ctx = await human_handoff(
                        ctx,
                        session=session,
                        presence=presence,
                        assigner=assigner,
                        reply_bus=reply_bus,
                        notification_bus=notification_bus,
                    )

            if semantic_cache is not None and ctx.reply_text and ctx.reply_provider != "system":
                ctx = await semantic_cache_write(ctx, session=session, cache=semantic_cache)

        ctx = await publish_outbound(
            ctx,
            session=session,
            publisher=outbound_publisher,
            reply_bus=reply_bus,
            short_term=short_term,
        )

        if summarizer is not None and ctx.conversation_id is not None and ctx.reply_text:
            recent = await short_term.recent(ctx.conversation_id) if short_term is not None else []
            # Summarization failures never fail the reply path.
            with contextlib.suppress(Exception):
                await summarizer.maybe_summarize(
                    session,
                    conversation_id=ctx.conversation_id,
                    company_id=ctx.envelope.company_id,
                    turn_count=len(recent),
                    recent_turns=recent,
                )

        return ctx

    return _run


__all__ = ["Pipeline", "build_pipeline"]
