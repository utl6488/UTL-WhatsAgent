"""LLM router, cost tracker, budget guard.

Phase 9 wraps the raw `LLMClient` (from `app.ai.llm`) with:

* `LLMRouter` — walks `ai_configs.fallback_chain` on failure and returns the first
  successful `LLMResult`.
* `CostTracker` — post-call callback that inserts one `llm_usage` row per completion.
* `BudgetGuard` — pre-call check against the tenant's monthly spend; deny if capped.
"""

from app.llm.budget_guard import BudgetExceeded, BudgetGuard
from app.llm.cost_tracker import CostTracker, TokenPricing, default_pricing
from app.llm.router import LLMRouter, LLMRouterError, RouterAttempt

__all__ = [
    "BudgetExceeded",
    "BudgetGuard",
    "CostTracker",
    "LLMRouter",
    "LLMRouterError",
    "RouterAttempt",
    "TokenPricing",
    "default_pricing",
]
