"""Month-end invoice generator.

Reads the `usage_monthly_rollup` row for the target (company, year_month), joins it with
the tenant's active `Subscription`, and inserts a single `Invoice` row with a snapshot of
plan pricing plus overage line items derived from plan limits.

Idempotent: the (company_id, period_start, period_end) unique constraint means re-running
the same month for a tenant returns the existing invoice without duplicating it.

Scope note: Phase 12 is rows-only. PDF rendering + Stripe integration land in the
commercialization phase (PLAN §35 Phase E). This module intentionally has no external
service dependencies.
"""

from __future__ import annotations

import uuid
from calendar import monthrange
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import (
    BillingPlan,
    Invoice,
    Subscription,
    UsageMonthlyRollup,
)
from utl_shared.observability import get_logger

_log = get_logger(__name__)


def _period_bounds(year_month: str) -> tuple[date, date]:
    """Return (first_day, last_day_inclusive) for a 'YYYY-MM' string."""

    year = int(year_month[:4])
    month = int(year_month[5:7])
    _, last_day = monthrange(year, month)
    return date(year, month, 1), date(year, month, last_day)


async def generate_invoice_for_month(
    session: AsyncSession,
    company_id: uuid.UUID,
    *,
    year_month: str,
) -> Invoice | None:
    """Create an `Invoice` row for `(company_id, year_month)` if one doesn't already exist.

    Returns the invoice (new or existing) or `None` if the tenant has no active plan and
    no usage — in that case there's nothing to bill for.
    """

    period_start, period_end = _period_bounds(year_month)

    existing = (
        await session.scalars(
            select(Invoice)
            .where(
                Invoice.company_id == company_id,
                Invoice.period_start == period_start,
                Invoice.period_end == period_end,
            )
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing is not None:
        return existing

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
    plan: BillingPlan | None = None
    if subscription is not None:
        plan = (
            await session.scalars(
                select(BillingPlan)
                .where(BillingPlan.id == subscription.plan_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()

    rollup = (
        await session.scalars(
            select(UsageMonthlyRollup)
            .where(
                UsageMonthlyRollup.company_id == company_id,
                UsageMonthlyRollup.year_month == year_month,
            )
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()

    if plan is None and rollup is None:
        _log.info(
            "invoice.skip.no_plan_no_usage",
            company_id=str(company_id),
            year_month=year_month,
        )
        return None

    line_items: list[dict[str, Any]] = []
    subtotal_cents = 0

    if plan is not None:
        base_cents = int((Decimal(plan.price_usd_month) * Decimal(100)).to_integral_value())
        line_items.append(
            {
                "description": f"{plan.name} plan — {year_month}",
                "kind": "plan_base",
                "quantity": 1,
                "amount_usd_cents": base_cents,
            }
        )
        subtotal_cents += base_cents

        # Overage: charge the LLM cost above the plan's monthly budget. Simple linear
        # markup — refined in the pricing-model iteration post-Phase 12.
        if rollup is not None:
            plan_budget_usd = Decimal(str((plan.limits or {}).get("budget_monthly_usd") or 0))
            actual_cost_usd = Decimal(rollup.llm_cost_usd or 0)
            if plan_budget_usd > 0 and actual_cost_usd > plan_budget_usd:
                overage_usd = actual_cost_usd - plan_budget_usd
                overage_cents = int((overage_usd * Decimal(100)).to_integral_value())
                if overage_cents > 0:
                    line_items.append(
                        {
                            "description": (
                                f"LLM usage overage — {overage_usd:.4f} USD above "
                                f"plan budget of {plan_budget_usd:.2f} USD"
                            ),
                            "kind": "llm_overage",
                            "quantity": 1,
                            "amount_usd_cents": overage_cents,
                        }
                    )
                    subtotal_cents += overage_cents

    invoice = Invoice(
        company_id=company_id,
        subscription_id=subscription.id if subscription is not None else None,
        plan_code=plan.code if plan is not None else "none",
        period_start=period_start,
        period_end=period_end,
        status="issued",
        subtotal_usd_cents=subtotal_cents,
        line_items=line_items,
    )
    session.add(invoice)
    await session.flush()
    _log.info(
        "invoice.generated",
        company_id=str(company_id),
        year_month=year_month,
        subtotal_usd_cents=subtotal_cents,
        line_items=len(line_items),
    )
    return invoice


__all__ = ["generate_invoice_for_month"]
