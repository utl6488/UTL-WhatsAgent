"""Long-term memory: incremental conversation summary.

Every N assistant turns we ask the LLM router to update `conversations.summary`
with the accumulated context. Small models are cheap and fast for this — the router
uses the tenant's active AiConfig so the same fallback chain applies. Summarization
is fire-and-forget from the caller's perspective: failures log a warning and leave
the summary intact.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import AiConfig, Conversation
from utl_shared.observability import get_logger

from app.ai.llm import LLMMessage
from app.llm.budget_guard import BudgetExceededError
from app.llm.router import LLMRouter, LLMRouterError
from app.memory.short_term import TurnRecord

_log = get_logger(__name__)


SUMMARIZER_INSTRUCTION = (
    "You maintain a rolling short summary of a WhatsApp customer-support conversation. "
    "Given the previous summary and the latest turns, produce an updated summary in 3-5 "
    "sentences. Keep the customer's stated goal, any commitments/promises, and any open "
    "questions the bot still needs to answer. Do NOT invent facts. Reply with the summary "
    "text only, no preface."
)


class LongTermSummarizer:
    def __init__(
        self,
        router: LLMRouter,
        *,
        every_n_turns: int = 6,
        max_summary_chars: int = 1500,
    ) -> None:
        self._router = router
        self._every = max(1, every_n_turns)
        self._max_summary_chars = max_summary_chars

    async def maybe_summarize(
        self,
        session: AsyncSession,
        *,
        conversation_id: uuid.UUID,
        company_id: uuid.UUID,
        turn_count: int,
        recent_turns: list[TurnRecord],
    ) -> str | None:
        """Run the summarizer if `turn_count` crosses the configured threshold.

        Returns the new summary string when written, else None.
        """

        if turn_count == 0 or turn_count % self._every != 0:
            return None
        if not recent_turns:
            return None

        conv = (
            await session.scalars(
                select(Conversation)
                .where(Conversation.id == conversation_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if conv is None:
            return None

        config = (
            await session.scalars(
                select(AiConfig)
                .where(AiConfig.company_id == company_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if config is None:
            return None

        prior_summary = (conv.summary or "").strip() or "(no prior summary)"
        recent_block = "\n".join(f"{t.role}: {t.text.strip()}" for t in recent_turns)

        user_message = (
            f"Previous summary:\n{prior_summary}\n\n"
            f"Latest turns:\n{recent_block}\n\n"
            "Produce the updated summary now."
        )

        try:
            result, _attempts = await self._router.complete(
                session=session,
                config=config,
                messages=[
                    LLMMessage(role="system", content=SUMMARIZER_INSTRUCTION),
                    LLMMessage(role="user", content=user_message),
                ],
                conversation_id=conversation_id,
                message_id=None,
            )
        except (BudgetExceededError, LLMRouterError) as exc:
            _log.warning("memory.summarizer_skipped", err=str(exc)[:200])
            return None

        summary_text = result.text.strip()[: self._max_summary_chars]
        if not summary_text:
            return None
        conv.summary = summary_text
        await session.flush()
        return summary_text


__all__ = ["LongTermSummarizer"]
