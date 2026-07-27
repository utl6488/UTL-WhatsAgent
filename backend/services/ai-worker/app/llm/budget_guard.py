"""Per-tenant monthly budget guard.

Design:

* Redis holds the current month's spend for each tenant in a hash keyed
  `llm:cost:{company_id}:{YYYY-MM}` with a single field `cents` (integer). Using an
  integer avoids float rounding and lets us `INCRBY` atomically per call.
* On cache miss we hydrate from Postgres: `SUM(cost_usd)` over the current month.
* Pre-call `check()` returns True if the tenant is under-budget or the cap is 0
  (unlimited). Otherwise raises `BudgetExceeded`.
* Post-call `record()` (called by the router after a successful completion) bumps
  the counter by the actual cost from `LlmUsage`.

The Redis key TTL is set to ~35 days so a partial-month redeploy still shares the
same counter, and the key expires naturally when the next month rolls over.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import LlmUsage
from utl_shared.observability import get_logger

_log = get_logger(__name__)

_MONTH_TTL_SECONDS = 35 * 24 * 60 * 60


class BudgetExceededError(Exception):
    """Raised by `BudgetGuard.check()` when the tenant is over their monthly cap."""

    def __init__(self, company_id: uuid.UUID, spent_usd: Decimal, cap_usd: Decimal) -> None:
        super().__init__(f"tenant {company_id} spent ${spent_usd:.2f} / ${cap_usd:.2f} this month")
        self.company_id = company_id
        self.spent_usd = spent_usd
        self.cap_usd = cap_usd


# Preserve the shorter name callers used in Phase 9 code as a compatibility alias so
# imports like `from app.llm import BudgetExceeded` keep working.
BudgetExceeded = BudgetExceededError


class BudgetRedis(Protocol):
    async def get(self, key: str) -> str | bytes | None: ...

    async def set(self, key: str, value: str, ex: int | None = ...) -> Any: ...

    async def incrby(self, key: str, amount: int) -> int: ...

    async def expire(self, key: str, seconds: int) -> Any: ...


def _month_key(company_id: uuid.UUID, when: datetime | None = None) -> str:
    ts = when or datetime.now(UTC)
    return f"llm:cost:{company_id}:{ts.year:04d}-{ts.month:02d}"


def _month_start(when: datetime | None = None) -> datetime:
    ts = when or datetime.now(UTC)
    return datetime(ts.year, ts.month, 1, tzinfo=UTC)


class BudgetGuard:
    def __init__(self, redis: BudgetRedis) -> None:
        self._redis = redis

    async def spent_cents(
        self, session: AsyncSession, company_id: uuid.UUID, *, when: datetime | None = None
    ) -> int:
        """Return the tenant's spend for `when`'s month in integer cents.

        Reads Redis first; falls back to `SUM(cost_usd)` on cache miss, then primes
        Redis with the derived value.
        """

        key = _month_key(company_id, when)
        cached = await self._redis.get(key)
        if cached is not None:
            try:
                return int(cached)
            except (ValueError, TypeError):
                _log.warning("budget_guard.corrupt_cache", key=key, value=str(cached))

        month_start = _month_start(when)
        total = (
            await session.scalars(
                select(func.coalesce(func.sum(LlmUsage.cost_usd), 0))
                .where(
                    LlmUsage.company_id == company_id,
                    LlmUsage.created_at >= month_start,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).one()
        cents = int((Decimal(total) * Decimal(100)).to_integral_value())
        await self._redis.set(key, str(cents), ex=_MONTH_TTL_SECONDS)
        return cents

    async def check(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        cap_usd: Decimal,
        when: datetime | None = None,
    ) -> None:
        """Raise `BudgetExceeded` if the tenant is at or over their monthly cap."""

        cap = Decimal(cap_usd)
        if cap <= 0:
            return  # unlimited
        cents = await self.spent_cents(session, company_id, when=when)
        spent = (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))
        if spent >= cap:
            raise BudgetExceededError(company_id, spent, cap)

    async def record(
        self,
        company_id: uuid.UUID,
        cost_usd: Decimal,
        *,
        when: datetime | None = None,
    ) -> None:
        """Bump the tenant's Redis counter by `cost_usd`, in cents.

        Idempotency is provided by the LlmUsage row insert — this counter is a fast
        cache, not the source of truth. If Redis loses the key we rehydrate on the
        next `spent_cents` call.
        """

        cents = int((Decimal(cost_usd) * Decimal(100)).to_integral_value())
        if cents <= 0:
            return
        key = _month_key(company_id, when)
        new_val = await self._redis.incrby(key, cents)
        # First-ever incrby leaves the key TTL-less; refresh it defensively.
        if new_val == cents:
            await self._redis.expire(key, _MONTH_TTL_SECONDS)


__all__ = ["BudgetExceeded", "BudgetExceededError", "BudgetGuard", "BudgetRedis"]
