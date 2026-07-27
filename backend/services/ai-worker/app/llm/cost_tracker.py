"""Cost tracker — writes one `llm_usage` row per completion.

Pricing comes from a small in-memory table keyed on the LiteLLM model string
(`provider/model`). Unknown models bill at $0 and log a warning; Phase 12 will move
this into a config table so ops can add prices without a redeploy.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import LlmUsage
from utl_shared.observability import get_logger

from app.ai.llm import LLMResult

_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TokenPricing:
    """USD price per 1K tokens."""

    input_per_1k: Decimal
    output_per_1k: Decimal

    def cost(self, prompt_tokens: int, completion_tokens: int) -> Decimal:
        prompt = (Decimal(prompt_tokens) / Decimal(1000)) * self.input_per_1k
        completion = (Decimal(completion_tokens) / Decimal(1000)) * self.output_per_1k
        return (prompt + completion).quantize(Decimal("0.000001"))


# Prices as of Phase 9 (Jul 2026). Kept intentionally short — the router only routes
# through a handful of models in the MVP; expansions land in Phase 12's billing config.
def default_pricing() -> dict[str, TokenPricing]:
    return {
        "openai/gpt-4o-mini": TokenPricing(Decimal("0.00015"), Decimal("0.0006")),
        "openai/gpt-4o": TokenPricing(Decimal("0.0025"), Decimal("0.01")),
        "openai/gpt-4-turbo": TokenPricing(Decimal("0.01"), Decimal("0.03")),
        "anthropic/claude-3-5-sonnet-latest": TokenPricing(Decimal("0.003"), Decimal("0.015")),
        "anthropic/claude-3-haiku-20240307": TokenPricing(Decimal("0.00025"), Decimal("0.00125")),
        "echo/reply-1": TokenPricing(Decimal("0"), Decimal("0")),
    }


class CostTracker:
    """Post-call hook: given an `LLMResult`, insert an `llm_usage` row.

    `session` and `company_id` are captured per-message by the router before it hands
    the tracker to a `_call_with_tracker` invocation. Keeping this stateless-per-call
    makes it trivial to swap in a batch buffer in Phase 12.
    """

    def __init__(self, pricing: dict[str, TokenPricing] | None = None) -> None:
        self._pricing = pricing if pricing is not None else default_pricing()

    def price_for(self, model: str) -> TokenPricing:
        pricing = self._pricing.get(model)
        if pricing is not None:
            return pricing
        # Try the bare model portion (e.g. LiteLLM sometimes returns "gpt-4o-mini" without
        # the provider prefix in the response). Fall back to zero-cost + a warning so we
        # don't ever silently double-charge if a rename creeps in.
        bare = model.split("/", 1)[-1] if "/" in model else model
        for key, value in self._pricing.items():
            if key.endswith("/" + bare) or key == bare:
                return value
        _log.warning("cost_tracker.unknown_model", model=model)
        return TokenPricing(Decimal("0"), Decimal("0"))

    async def record(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        result: LLMResult,
        latency_ms: int,
        status: str = "ok",
        error: str | None = None,
        conversation_id: uuid.UUID | None = None,
        message_id: uuid.UUID | None = None,
        extra: dict[str, Any] | None = None,
    ) -> LlmUsage:
        pricing = self.price_for(result.model)
        cost = pricing.cost(result.prompt_tokens, result.completion_tokens)
        row = LlmUsage(
            company_id=company_id,
            conversation_id=conversation_id,
            message_id=message_id,
            provider=result.provider,
            model=result.model,
            request_id=str(result.raw.get("id")) if result.raw.get("id") else None,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.prompt_tokens + result.completion_tokens,
            cost_usd=cost,
            latency_ms=latency_ms,
            status=status,
            error=error,
            extra=extra or {},
        )
        session.add(row)
        await session.flush()
        return row


__all__ = ["CostTracker", "TokenPricing", "default_pricing"]
