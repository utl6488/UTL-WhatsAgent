"""llm_call — route the assembled prompt through the LLM router with fallback + cost.

Phase 8 hit a single `LLMClient` directly. Phase 9 replaces that with `LLMRouter`,
which:

* walks `ai_configs.fallback_chain` on failure,
* writes one `llm_usage` row per attempt (via `CostTracker`),
* short-circuits with the tenant's `budget_reply_when_exceeded` text if
  `BudgetGuard.check` reports over-cap — no LLM call is made, and downstream
  publish_outbound still sends a reply so the customer isn't left hanging.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.observability import get_logger

from app.ai import get_or_create_default_ai_config
from app.ai.llm import LLMMessage
from app.graph.context import PipelineContext
from app.llm.budget_guard import BudgetExceeded
from app.llm.router import LLMRouter

_log = get_logger(__name__)


async def llm_call(
    ctx: PipelineContext,
    *,
    session: AsyncSession,
    router: LLMRouter,
) -> PipelineContext:
    if not ctx.system_prompt or not ctx.user_prompt:
        return ctx

    config = await get_or_create_default_ai_config(session, ctx.envelope.company_id)

    try:
        result, attempts = await router.complete(
            session=session,
            config=config,
            messages=[
                LLMMessage(role="system", content=ctx.system_prompt),
                LLMMessage(role="user", content=ctx.user_prompt),
            ],
            conversation_id=ctx.conversation_id,
            message_id=ctx.message_id,
        )
    except BudgetExceeded as exc:
        _log.warning(
            "llm.budget_exceeded",
            correlation_id=ctx.correlation_id,
            company_id=str(ctx.envelope.company_id),
            spent_usd=str(exc.spent_usd),
            cap_usd=str(exc.cap_usd),
        )
        return ctx.model_copy(
            update={
                "reply_text": config.budget_reply_when_exceeded,
                "reply_model": "system/budget-cap",
                "reply_provider": "system",
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "metadata": {
                    **ctx.metadata,
                    "budget_exceeded": True,
                    "spent_usd": str(exc.spent_usd),
                    "cap_usd": str(exc.cap_usd),
                },
            }
        )

    _log.info(
        "llm.call.done",
        correlation_id=ctx.correlation_id,
        company_id=str(ctx.envelope.company_id),
        model=result.model,
        provider=result.provider,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        attempts=len(attempts),
    )
    return ctx.model_copy(
        update={
            "reply_text": result.text,
            "reply_model": result.model,
            "reply_provider": result.provider,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
        }
    )


__all__ = ["llm_call"]
