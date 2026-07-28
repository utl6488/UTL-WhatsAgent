"""Per-tenant budget guard.

Design:

* Redis holds the current period's spend for each tenant in a hash keyed
  `llm:cost:{company_id}:{YYYY-MM}` (monthly) and `llm:cost:{company_id}:{YYYY-MM-DD}`
  (daily). Values are integer cents so `INCRBY` is atomic and float rounding never
  corrupts the counter.
* On cache miss we hydrate from Postgres: `SUM(cost_usd)` over the target period.
* Pre-call `check()` compares the monthly counter against the tenant's cap; if a
  daily cap is also provided it enforces that too. A cap of 0 means unlimited.
* Post-call `record()` bumps both counters.

**Phase 12 update:** the effective cap is the *minimum* of the tenant's per-tenant
`AiConfig.budget_usd_month` override and the plan-level ceiling from
`billing_plans.limits.budget_monthly_usd`. Plans also carry a daily ceiling
(`budget_daily_usd`) that the guard enforces via a separate day counter. Callers
resolve the effective caps via `effective_caps_for(...)` and pass both to `check()`.

The Redis key TTL is set to ~35 days so a partial-month redeploy still shares the
same counter, and monthly keys expire naturally when the next month rolls over.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import AiConfig, BillingPlan, LlmUsage, Subscription
from utl_shared.observability import get_logger

_log = get_logger(__name__)

_MONTH_TTL_SECONDS = 35 * 24 * 60 * 60
_DAY_TTL_SECONDS = 48 * 60 * 60  # 2 days — covers the tail of yesterday plus today


class BudgetExceededError(Exception):
    """Raised by `BudgetGuard.check()` when the tenant is at or over a cap.

    `period` is `"month"` or `"day"` so upstream callers can log which limit tripped
    and downstream tests can assert on it. Older code that only knew about the monthly
    cap still works — `period` defaults to `"month"`.
    """

    def __init__(
        self,
        company_id: uuid.UUID,
        spent_usd: Decimal,
        cap_usd: Decimal,
        *,
        period: str = "month",
    ) -> None:
        super().__init__(
            f"tenant {company_id} spent ${spent_usd:.2f} / ${cap_usd:.2f} this {period}"
        )
        self.company_id = company_id
        self.spent_usd = spent_usd
        self.cap_usd = cap_usd
        self.period = period


@dataclass(frozen=True, slots=True)
class EffectiveCaps:
    """Resolved (monthly, daily) budget ceilings for a single check.

    A cap of `Decimal(0)` means "unlimited on this axis". The guard treats a
    missing daily cap as unlimited so pre-Phase-12 callers passing only a monthly
    cap keep working.
    """

    monthly_usd: Decimal
    daily_usd: Decimal = Decimal(0)


async def effective_caps_for(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    ai_config: AiConfig,
) -> EffectiveCaps:
    """Combine the tenant override (`AiConfig.budget_usd_month`) with the plan ceiling.

    Rule (Phase 12): the *lower* of the two applies to protect us from a tenant
    self-serving a bigger monthly override than the plan allows. A zero value on
    either side means "no cap on that side", not "cap at zero".
    """

    tenant_override = Decimal(ai_config.budget_usd_month or 0)

    plan_monthly = Decimal(0)
    plan_daily = Decimal(0)

    subscription = (
        await session.scalars(
            select(Subscription)
            .where(
                Subscription.company_id == company_id,
                Subscription.status == "active",
            )
            .execution_options(skip_tenant_filter=True)
        )
    ).first()
    if subscription is not None:
        plan = (
            await session.scalars(
                select(BillingPlan)
                .where(BillingPlan.id == subscription.plan_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if plan is not None:
            limits = plan.limits or {}
            plan_monthly = Decimal(str(limits.get("budget_monthly_usd") or 0))
            plan_daily = Decimal(str(limits.get("budget_daily_usd") or 0))

    if tenant_override > 0 and plan_monthly > 0:
        monthly = min(tenant_override, plan_monthly)
    else:
        monthly = tenant_override if tenant_override > 0 else plan_monthly

    return EffectiveCaps(monthly_usd=monthly, daily_usd=plan_daily)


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


def _day_key(company_id: uuid.UUID, when: datetime | None = None) -> str:
    ts = when or datetime.now(UTC)
    return f"llm:cost:{company_id}:{ts.year:04d}-{ts.month:02d}-{ts.day:02d}"


def _month_start(when: datetime | None = None) -> datetime:
    ts = when or datetime.now(UTC)
    return datetime(ts.year, ts.month, 1, tzinfo=UTC)


def _day_start(when: datetime | None = None) -> datetime:
    ts = when or datetime.now(UTC)
    return datetime(ts.year, ts.month, ts.day, tzinfo=UTC)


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

    async def spent_cents_day(
        self, session: AsyncSession, company_id: uuid.UUID, *, when: datetime | None = None
    ) -> int:
        """Return the tenant's spend for `when`'s day in integer cents.

        Symmetrical to `spent_cents` but keyed on the day. Cache miss falls back to
        `SUM(cost_usd)` for the current UTC day.
        """

        key = _day_key(company_id, when)
        cached = await self._redis.get(key)
        if cached is not None:
            try:
                return int(cached)
            except (ValueError, TypeError):
                _log.warning("budget_guard.corrupt_cache", key=key, value=str(cached))

        day_start = _day_start(when)
        total = (
            await session.scalars(
                select(func.coalesce(func.sum(LlmUsage.cost_usd), 0))
                .where(
                    LlmUsage.company_id == company_id,
                    LlmUsage.created_at >= day_start,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).one()
        cents = int((Decimal(total) * Decimal(100)).to_integral_value())
        await self._redis.set(key, str(cents), ex=_DAY_TTL_SECONDS)
        return cents

    async def check(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        cap_usd: Decimal,
        daily_cap_usd: Decimal | None = None,
        when: datetime | None = None,
    ) -> None:
        """Raise `BudgetExceeded` if the tenant is at/over their monthly or daily cap.

        `cap_usd` is the effective monthly cap (already reduced against the plan
        ceiling by the caller — use `effective_caps_for` to compute it). Pass
        `daily_cap_usd` to also enforce a daily ceiling; omit or set to 0 for
        monthly-only mode (pre-Phase-12 behaviour).
        """

        cap = Decimal(cap_usd)
        if cap > 0:
            cents = await self.spent_cents(session, company_id, when=when)
            spent = (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))
            if spent >= cap:
                raise BudgetExceededError(company_id, spent, cap, period="month")

        if daily_cap_usd is not None:
            daily_cap = Decimal(daily_cap_usd)
            if daily_cap > 0:
                day_cents = await self.spent_cents_day(session, company_id, when=when)
                day_spent = (Decimal(day_cents) / Decimal(100)).quantize(Decimal("0.01"))
                if day_spent >= daily_cap:
                    raise BudgetExceededError(
                        company_id, day_spent, daily_cap, period="day"
                    )

    async def record(
        self,
        company_id: uuid.UUID,
        cost_usd: Decimal,
        *,
        when: datetime | None = None,
    ) -> None:
        """Bump the tenant's monthly + daily Redis counters by `cost_usd`, in cents.

        Idempotency is provided by the LlmUsage row insert — these counters are a
        fast cache, not the source of truth. If Redis loses a key we rehydrate on
        the next `spent_cents*` call.
        """

        cents = int((Decimal(cost_usd) * Decimal(100)).to_integral_value())
        if cents <= 0:
            return

        month = _month_key(company_id, when)
        new_month = await self._redis.incrby(month, cents)
        if new_month == cents:
            await self._redis.expire(month, _MONTH_TTL_SECONDS)

        day = _day_key(company_id, when)
        new_day = await self._redis.incrby(day, cents)
        if new_day == cents:
            await self._redis.expire(day, _DAY_TTL_SECONDS)


__all__ = [
    "BudgetExceeded",
    "BudgetExceededError",
    "BudgetGuard",
    "BudgetRedis",
    "EffectiveCaps",
    "effective_caps_for",
]
