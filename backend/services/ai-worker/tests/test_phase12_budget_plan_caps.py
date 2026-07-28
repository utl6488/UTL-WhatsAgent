"""Phase 12 — budget guard folds plan ceilings + enforces daily cap."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from typing import Any

import pytest
from app.llm.budget_guard import (
    BudgetExceededError,
    BudgetGuard,
    EffectiveCaps,
    effective_caps_for,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from utl_shared.models import (
    AiConfig,
    BillingPlan,
    LlmUsage,
    Subscription,
)


class FakeBudgetRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> str:
        self.store[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return "OK"

    async def incrby(self, key: str, amount: int) -> int:
        current = int(self.store.get(key, "0")) + amount
        self.store[key] = str(current)
        return current

    async def expire(self, key: str, seconds: int) -> int:
        if key in self.store:
            self.ttls[key] = seconds
            return 1
        return 0


async def _seed_plan_and_subscription(
    session_factory: async_sessionmaker,
    company_id: uuid.UUID,
    *,
    plan_code: str,
    limits: dict[str, Any],
    price: str = "49.00",
) -> uuid.UUID:
    async with session_factory() as session:
        existing = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == plan_code))
        ).one_or_none()
        if existing is None:
            plan = BillingPlan(
                code=plan_code, name=plan_code.title(), price_usd_month=Decimal(price), limits=limits
            )
            session.add(plan)
            await session.flush()
        else:
            plan = existing
            plan.limits = limits
            await session.flush()

        # Reset subscriptions so re-runs are clean.
        await session.execute(
            Subscription.__table__.delete().where(Subscription.company_id == company_id)
        )
        from datetime import UTC, datetime, timedelta

        session.add(
            Subscription(
                company_id=company_id,
                plan_id=plan.id,
                status="active",
                current_period_start=datetime.now(UTC),
                current_period_end=datetime.now(UTC) + timedelta(days=30),
            )
        )
        await session.commit()
        return plan.id


async def _ai_config(session_factory: async_sessionmaker, company_id: uuid.UUID) -> AiConfig:
    async with session_factory() as session:
        cfg = (
            await session.scalars(select(AiConfig).where(AiConfig.company_id == company_id))
        ).one_or_none()
        if cfg is None:
            cfg = AiConfig(company_id=company_id)
            session.add(cfg)
            await session.commit()
        return cfg


async def test_effective_caps_takes_min_of_tenant_and_plan_monthly(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    company_id = seeded_account["company_id"]
    await _seed_plan_and_subscription(
        session_factory,
        company_id,
        plan_code="starter",
        limits={"budget_monthly_usd": 200, "budget_daily_usd": 10},
    )
    cfg = await _ai_config(session_factory, company_id)
    cfg.budget_usd_month = Decimal("500")  # tenant *wants* more than plan allows

    async with session_factory() as session:
        caps = await effective_caps_for(session, company_id=company_id, ai_config=cfg)

    # Plan ceiling wins because it's smaller.
    assert caps.monthly_usd == Decimal("200")
    assert caps.daily_usd == Decimal("10")


async def test_effective_caps_falls_back_to_plan_when_tenant_unset(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    company_id = seeded_account["company_id"]
    await _seed_plan_and_subscription(
        session_factory,
        company_id,
        plan_code="starter",
        limits={"budget_monthly_usd": 200, "budget_daily_usd": 10},
    )
    cfg = await _ai_config(session_factory, company_id)
    cfg.budget_usd_month = Decimal("0")  # unlimited on tenant side

    async with session_factory() as session:
        caps = await effective_caps_for(session, company_id=company_id, ai_config=cfg)

    assert caps.monthly_usd == Decimal("200")
    assert caps.daily_usd == Decimal("10")


async def test_effective_caps_returns_zero_when_no_subscription(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    company_id = seeded_account["company_id"]
    cfg = await _ai_config(session_factory, company_id)
    cfg.budget_usd_month = Decimal("0")

    async with session_factory() as session:
        caps = await effective_caps_for(session, company_id=company_id, ai_config=cfg)

    assert caps == EffectiveCaps(monthly_usd=Decimal("0"), daily_usd=Decimal("0"))


async def test_budget_guard_raises_on_daily_cap_exceeded(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    company_id = seeded_account["company_id"]
    async with session_factory() as session:
        # $2 already spent today via one LlmUsage row.
        session.add(
            LlmUsage(
                company_id=company_id,
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                cost_usd=Decimal("2.00"),
                latency_ms=1,
            )
        )
        await session.commit()

    guard = BudgetGuard(FakeBudgetRedis())
    async with session_factory() as session:
        with pytest.raises(BudgetExceededError) as info:
            await guard.check(
                session,
                company_id=company_id,
                cap_usd=Decimal("0"),  # monthly unlimited
                daily_cap_usd=Decimal("1"),  # but daily cap is $1, and we're at $2
            )
    assert info.value.period == "day"


async def test_budget_guard_record_updates_both_counters(
    seeded_account: dict[str, Any],
) -> None:
    redis = FakeBudgetRedis()
    guard = BudgetGuard(redis)
    await guard.record(seeded_account["company_id"], Decimal("0.42"))
    # Expect exactly two keys — one monthly, one daily — each holding "42".
    values = sorted(redis.store.values())
    assert values == ["42", "42"]
    for key in redis.store:
        assert redis.ttls[key] > 0


async def test_budget_guard_month_cap_still_wins_over_daily(
    session_factory: async_sessionmaker,
    seeded_account: dict[str, Any],
) -> None:
    """If the monthly cap trips first, the exception's period reads 'month'."""

    company_id = seeded_account["company_id"]
    async with session_factory() as session:
        session.add(
            LlmUsage(
                company_id=company_id,
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                cost_usd=Decimal("50.00"),
                latency_ms=1,
            )
        )
        await session.commit()

    guard = BudgetGuard(FakeBudgetRedis())
    async with session_factory() as session:
        with pytest.raises(BudgetExceededError) as info:
            await guard.check(
                session,
                company_id=company_id,
                cap_usd=Decimal("20"),
                daily_cap_usd=Decimal("100"),
            )
    assert info.value.period == "month"


_ = asyncio  # imported for asyncio-tolerant fixture wiring in future extensions
