"""/billing — tenant-facing subscription + usage + invoices (Phase 12).

Every endpoint requires `billing:read`. The routes are read-only; plan changes and
payment method updates land in the commercialization phase (PLAN §35 Phase E).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import (
    BillingPlan,
    Invoice,
    Subscription,
    UsageMonthlyRollup,
)

from app.analytics.rollups import refresh_monthly_rollup
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.services.audit import record_audit

router = APIRouter(prefix="/billing", tags=["billing"])


class PaymentMethodRequest(BaseModel):
    paymentMethodId: str = Field(min_length=1, max_length=255)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _current_year_month() -> str:
    now = datetime.now(UTC)
    return f"{now.year:04d}-{now.month:02d}"


async def _load_active_subscription(
    session: AsyncSession, company_id: Any
) -> tuple[Subscription | None, BillingPlan | None]:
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
    return subscription, plan


@router.get("/plan", dependencies=[Depends(require("billing:read"))])
async def billing_plan(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Current subscription + plan snapshot."""

    subscription, plan = await _load_active_subscription(session, user.company_id)
    if subscription is None or plan is None:
        return {"subscription": None, "plan": None}
    return {
        "subscription": {
            "id": str(subscription.id),
            "status": subscription.status,
            "current_period_start": subscription.current_period_start.isoformat(),
            "current_period_end": subscription.current_period_end.isoformat(),
            "canceled_at": (
                subscription.canceled_at.isoformat() if subscription.canceled_at else None
            ),
        },
        "plan": {
            "id": str(plan.id),
            "code": plan.code,
            "name": plan.name,
            "price_usd_month": float(Decimal(plan.price_usd_month)),
            "limits": plan.limits or {},
            "features": plan.features or {},
        },
    }


@router.get("/usage/current", dependencies=[Depends(require("billing:read"))])
async def billing_usage_current(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Current-month usage vs plan limits.

    Refreshes the monthly rollup on-read so a dashboard load right after new activity
    reflects reality without waiting for the next scheduled pass. The scheduler still
    owns the periodic refresh — this is a "no stale window at the moment the user
    looks" convenience, not the source of truth.
    """

    year_month = _current_year_month()
    await refresh_monthly_rollup(session, user.company_id, year_month=year_month)

    subscription, plan = await _load_active_subscription(session, user.company_id)
    rollup = (
        await session.scalars(
            select(UsageMonthlyRollup).where(
                UsageMonthlyRollup.company_id == user.company_id,
                UsageMonthlyRollup.year_month == year_month,
            )
        )
    ).one_or_none()

    limits = (plan.limits or {}) if plan is not None else {}
    conv_month = int(limits.get("conversations_month") or 0)
    budget_month = float(limits.get("budget_monthly_usd") or 0)

    opened = int(rollup.conversations_opened) if rollup else 0
    llm_cost = float(Decimal(rollup.llm_cost_usd)) if rollup else 0.0

    return {
        "year_month": year_month,
        "plan_code": plan.code if plan is not None else None,
        "usage": {
            "messages_in": int(rollup.messages_in) if rollup else 0,
            "messages_out": int(rollup.messages_out) if rollup else 0,
            "conversations_opened": opened,
            "conversations_resolved": int(rollup.conversations_resolved) if rollup else 0,
            "handoff_count": int(rollup.handoff_count) if rollup else 0,
            "llm_calls": int(rollup.llm_calls) if rollup else 0,
            "llm_cost_usd": llm_cost,
        },
        "limits": {
            "conversations_month": conv_month,
            "budget_monthly_usd": budget_month,
            "api_rpm": int(limits.get("api_rpm") or 0),
            "budget_daily_usd": float(limits.get("budget_daily_usd") or 0),
        },
        "remaining": {
            "conversations_month": max(0, conv_month - opened) if conv_month else None,
            "budget_monthly_usd": max(0.0, budget_month - llm_cost) if budget_month else None,
        },
        "subscription_id": str(subscription.id) if subscription is not None else None,
    }


@router.get("/summary", dependencies=[Depends(require("billing:read"))])
async def billing_summary(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Aggregated view used by the frontend billing page.

    Shape matches `frontend/features/billing/hooks/useBillingSummary.ts::BillingSummary`
    — the response is wrapped in `{"data": ...}` because the consuming components read
    `data?.data?.currentPlan.*`. `paymentMethod` is null until a real Stripe (or other
    processor) integration lands; `nextBillingDate` maps to the subscription's
    `current_period_end`.
    """

    subscription, plan = await _load_active_subscription(session, user.company_id)
    if subscription is None or plan is None:
        return {"data": None}

    features_map = plan.features or {}
    feature_names = [
        k for k, v in features_map.items() if v is True or v == "true" or v == 1
    ] or list(features_map.keys())

    return {
        "data": {
            "currentPlan": {
                "id": str(plan.id),
                "name": plan.name,
                "price": float(Decimal(plan.price_usd_month)),
                "interval": "monthly",
                "features": feature_names,
            },
            "status": subscription.status,
            "nextBillingDate": subscription.current_period_end.isoformat(),
            "paymentMethod": None,
        }
    }


@router.post(
    "/cancel",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require("billing:manage"))],
)
async def billing_cancel(
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Cancel the active subscription for this tenant.

    Marks the subscription `canceled` and stamps `canceled_at`. Access continues
    through `current_period_end`; the invoicing job stops issuing new period rows
    once the subscription is no longer `active`.
    """

    subscription, _plan = await _load_active_subscription(session, user.company_id)
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "billing.subscription.not_found",
                    "message": "No active subscription to cancel.",
                }
            },
        )

    now = datetime.now(UTC)
    subscription.status = "canceled"
    subscription.canceled_at = now

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="billing.subscription.cancel",
        resource_type="subscription",
        resource_id=str(subscription.id),
        details={
            "period_end": subscription.current_period_end.isoformat(),
        },
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    return {
        "subscription_id": str(subscription.id),
        "status": subscription.status,
        "canceled_at": now.isoformat(),
        "access_ends_at": subscription.current_period_end.isoformat(),
    }


@router.post(
    "/payment-method",
    dependencies=[Depends(require("billing:manage"))],
)
async def billing_update_payment_method(
    payload: PaymentMethodRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Attach a payment method to the tenant's subscription.

    Not wired to Stripe yet — returns 501 so the frontend flow surfaces a clear
    message instead of a 404. The route exists so the hook + Stripe Elements form
    can be tested end-to-end against a real endpoint; wiring is a
    later-phase task.
    """

    _ = user, session, payload  # silence unused warnings
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail={
            "error": {
                "code": "billing.payment_method.not_configured",
                "message": (
                    "Payment provider is not configured on this deployment. "
                    "Contact support to update payment details."
                ),
            }
        },
    )


@router.get("/invoices", dependencies=[Depends(require("billing:read"))])
async def billing_invoices(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
) -> dict[str, Any]:
    """List historical invoices, most recent first."""

    rows = (
        await session.scalars(
            select(Invoice)
            .where(Invoice.company_id == user.company_id)
            .order_by(Invoice.period_start.desc())
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(inv.id),
                "plan_code": inv.plan_code,
                "period_start": inv.period_start.isoformat(),
                "period_end": inv.period_end.isoformat(),
                "status": inv.status,
                "subtotal_usd_cents": int(inv.subtotal_usd_cents),
                "subtotal_usd": round(int(inv.subtotal_usd_cents) / 100, 2),
                "line_items": inv.line_items or [],
                "issued_at": inv.issued_at.isoformat(),
                "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
            }
            for inv in rows
        ]
    }


__all__ = ["router"]
