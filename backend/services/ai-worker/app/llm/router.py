"""LLM router — resolves an `AiConfig` to a call plan and executes it with fallback.

`ai_configs.fallback_chain` is a JSONB list of strings (LiteLLM model names, e.g.
`["anthropic/claude-3-5-sonnet-latest", "openai/gpt-4o-mini"]`). The router calls the
primary (`default_provider/default_model`) first, then walks the chain on transient
errors. Each attempt writes a row to `llm_usage` via `CostTracker`, and the successful
completion additionally bumps the tenant's Redis budget counter via `BudgetGuard`.

Design notes:

* The router is stateless — one instance is safe to share across concurrent messages.
* We accept an injected `client_factory` so tests can substitute an in-memory client
  keyed on model name; prod uses a single `LiteLLMClient` for everything.
* Fallback triggers on any exception EXCEPT `BudgetExceeded` and a small list of
  provider-side "your prompt is bad" 4xx codes — LiteLLM surfaces those as
  `litellm.exceptions.BadRequestError` which we treat as terminal.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import AiConfig
from utl_shared.observability import get_logger

from app.ai.llm import LLMClient, LLMMessage, LLMResult
from app.llm.budget_guard import BudgetExceeded, BudgetGuard, effective_caps_for
from app.llm.cost_tracker import CostTracker

_log = get_logger(__name__)


class LLMRouterError(Exception):
    """Raised when every model in the fallback chain fails."""

    def __init__(self, message: str, attempts: list[RouterAttempt]) -> None:
        super().__init__(message)
        self.attempts = attempts


@dataclass(slots=True)
class RouterAttempt:
    """One entry per model we tried, in order."""

    model: str
    provider: str
    ok: bool
    latency_ms: int
    error: str | None = None
    result: LLMResult | None = None
    usage_id: uuid.UUID | None = None


ClientFactory = Callable[[str], LLMClient]


def _terminal_error(exc: BaseException) -> bool:
    """True if the exception should stop fallback (e.g. bad request the user must fix)."""

    # Import lazily so tests without litellm still work.
    try:
        import litellm.exceptions as le

        terminal_types: tuple[type[BaseException], ...] = (
            le.BadRequestError,  # 400 — prompt/tool-use error, retrying won't help
            le.AuthenticationError,  # 401 — wrong API key; every model in the same chain would fail
        )
    except Exception:
        terminal_types = ()

    if terminal_types and isinstance(exc, terminal_types):
        return True
    # BudgetExceeded is handled explicitly upstream, but if it bubbles here treat as terminal.
    return isinstance(exc, BudgetExceeded)


class LLMRouter:
    def __init__(
        self,
        *,
        client_factory: ClientFactory,
        cost_tracker: CostTracker,
        budget_guard: BudgetGuard | None = None,
    ) -> None:
        self._client_factory = client_factory
        self._cost_tracker = cost_tracker
        self._budget_guard = budget_guard

    def plan(self, config: AiConfig) -> list[str]:
        """Ordered list of models to attempt for this tenant."""

        primary = f"{config.default_provider}/{config.default_model}"
        chain: list[str] = [primary]
        raw = config.fallback_chain or []
        if isinstance(raw, dict):
            raw = raw.get("models") or raw.get("chain") or []
        for entry in raw:
            if isinstance(entry, str) and entry and entry not in chain:
                chain.append(entry)
        return chain

    async def complete(
        self,
        *,
        session: AsyncSession,
        config: AiConfig,
        messages: list[LLMMessage],
        conversation_id: uuid.UUID | None = None,
        message_id: uuid.UUID | None = None,
    ) -> tuple[LLMResult, list[RouterAttempt]]:
        """Attempt the plan in order. Return the first success + every attempt so far."""

        if self._budget_guard is not None:
            # Phase 12: fold the plan's monthly + daily ceilings onto the tenant's
            # per-tenant AiConfig override. `effective_caps_for` picks the lower of
            # (tenant override, plan monthly) and returns the plan's daily cap
            # verbatim (tenants can't override day-level).
            caps = await effective_caps_for(
                session, company_id=config.company_id, ai_config=config
            )
            await self._budget_guard.check(
                session,
                company_id=config.company_id,
                cap_usd=caps.monthly_usd,
                daily_cap_usd=caps.daily_usd,
            )

        attempts: list[RouterAttempt] = []
        for model in self.plan(config):
            provider = model.split("/", 1)[0] if "/" in model else "unknown"
            started = time.perf_counter()
            client = self._client_factory(model)
            try:
                result = await client.complete(
                    messages,
                    model=model,
                    temperature=config.temperature,
                    max_tokens=config.max_output_tokens,
                )
            except BaseException as exc:
                latency = int((time.perf_counter() - started) * 1000)
                attempts.append(
                    RouterAttempt(
                        model=model,
                        provider=provider,
                        ok=False,
                        latency_ms=latency,
                        error=str(exc)[:1024],
                    )
                )
                stub_result = LLMResult(
                    text="",
                    model=model,
                    provider=provider,
                    prompt_tokens=0,
                    completion_tokens=0,
                    raw={},
                )
                await self._cost_tracker.record(
                    session,
                    company_id=config.company_id,
                    result=stub_result,
                    latency_ms=latency,
                    status="error",
                    error=str(exc)[:2000],
                    conversation_id=conversation_id,
                    message_id=message_id,
                )
                if _terminal_error(exc):
                    raise LLMRouterError(f"terminal error from {model}", attempts) from exc
                _log.warning(
                    "llm.router.fallback",
                    model=model,
                    error=str(exc)[:200],
                    remaining=len(self.plan(config)) - len(attempts),
                )
                continue

            latency = int((time.perf_counter() - started) * 1000)
            usage_row = await self._cost_tracker.record(
                session,
                company_id=config.company_id,
                result=result,
                latency_ms=latency,
                status="ok",
                conversation_id=conversation_id,
                message_id=message_id,
            )
            if self._budget_guard is not None:
                await self._budget_guard.record(config.company_id, Decimal(usage_row.cost_usd))
            attempts.append(
                RouterAttempt(
                    model=model,
                    provider=provider,
                    ok=True,
                    latency_ms=latency,
                    result=result,
                    usage_id=usage_row.id,
                )
            )
            return result, attempts

        raise LLMRouterError("every model in fallback chain failed", attempts)


# Re-export for external callers that only want the router-facing surface.
__all__ = [
    "ClientFactory",
    "LLMRouter",
    "LLMRouterError",
    "RouterAttempt",
]

_ = field  # keep imported for future @dataclass fields on RouterAttempt
