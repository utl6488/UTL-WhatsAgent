"""/usage — token & cost time series + threshold alerts.

Reads roll up from `llm_usage` at query time (tenant volumes are small enough to
avoid pre-aggregating this specific view). Alerts persist in `usage_alerts` and
are consumed by the scheduled cost-rollup job to fire notifications on breach.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import LlmUsage, UsageAlert

from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.services.audit import record_audit

router = APIRouter(prefix="/usage", tags=["usage"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ---- Schemas --------------------------------------------------------------


class _AlertPayload(BaseModel):
    id: str | None = None
    threshold: float = Field(ge=0)
    method: Literal["email", "webhook"]
    target: str = Field(min_length=1, max_length=512)
    enabled: bool = True


class _AlertUpdateRequest(BaseModel):
    action: Literal["create", "update", "delete"]
    alert: _AlertPayload | None = None
    alertId: str | None = None


# ---- Helpers --------------------------------------------------------------


def _alert_to_dict(row: UsageAlert) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "threshold": float(Decimal(row.threshold_usd)),
        "method": row.method,
        "target": row.target,
        "enabled": bool(row.enabled),
    }


# ---- Routes ---------------------------------------------------------------


@router.get("/tokens", dependencies=[Depends(require("billing:read"))])
async def usage_tokens(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
) -> dict[str, Any]:
    """Daily total tokens + cost. Defaults to the last 30 days."""

    _ = user
    now = datetime.now(UTC)
    start = from_ or (now - timedelta(days=30))
    end = to or now

    day = func.date(LlmUsage.created_at).label("day")
    stmt = (
        select(
            day,
            func.coalesce(func.sum(LlmUsage.prompt_tokens + LlmUsage.completion_tokens), 0).label(
                "tokens"
            ),
            func.coalesce(func.sum(LlmUsage.cost_usd), 0).label("cost"),
        )
        .where(LlmUsage.created_at >= start, LlmUsage.created_at <= end)
        .group_by(day)
        .order_by(day.asc())
    )
    rows = (await session.execute(stmt)).all()
    return {
        "data": [
            {
                "date": (r.day.isoformat() if hasattr(r.day, "isoformat") else str(r.day)),
                "tokens": int(r.tokens or 0),
                "cost": float(Decimal(r.cost or 0)),
            }
            for r in rows
        ]
    }


@router.get("/cost", dependencies=[Depends(require("billing:read"))])
async def usage_cost(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
) -> dict[str, Any]:
    """Per-model cost breakdown with percentage share of the total."""

    _ = user
    now = datetime.now(UTC)
    start = from_ or (now - timedelta(days=30))
    end = to or now

    stmt = (
        select(
            LlmUsage.model,
            func.coalesce(func.sum(LlmUsage.prompt_tokens + LlmUsage.completion_tokens), 0).label(
                "tokens"
            ),
            func.coalesce(func.sum(LlmUsage.cost_usd), 0).label("cost"),
        )
        .where(LlmUsage.created_at >= start, LlmUsage.created_at <= end)
        .group_by(LlmUsage.model)
    )
    rows = (await session.execute(stmt)).all()

    total_cost = sum(float(Decimal(r.cost or 0)) for r in rows) or 0.0
    return {
        "data": [
            {
                "model": r.model,
                "tokens": int(r.tokens or 0),
                "cost": float(Decimal(r.cost or 0)),
                "percentage": (
                    round(float(Decimal(r.cost or 0)) / total_cost * 100, 2)
                    if total_cost > 0
                    else 0.0
                ),
            }
            for r in rows
        ]
    }


@router.get("/alerts", dependencies=[Depends(require("billing:read"))])
async def usage_alerts_list(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    _ = user
    rows = (await session.scalars(select(UsageAlert).order_by(UsageAlert.created_at.desc()))).all()
    return {"data": [_alert_to_dict(r) for r in rows]}


@router.patch("/alerts", dependencies=[Depends(require("billing:manage"))])
async def usage_alerts_update(
    payload: _AlertUpdateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Dispatch on `action` — mirrors the frontend hook shape.

    A more RESTful design would split these into POST/PATCH/DELETE endpoints, but
    the frontend already consumes this shape (`useUsageAlerts.ts`), so matching
    it beats churning the client.
    """

    if payload.action == "create":
        if payload.alert is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": {
                        "code": "usage.alert.missing_payload",
                        "message": "'alert' payload is required for create action.",
                    }
                },
            )
        row = UsageAlert(
            company_id=user.company_id,
            threshold_usd=Decimal(str(payload.alert.threshold)),
            method=payload.alert.method,
            target=payload.alert.target,
            enabled=payload.alert.enabled,
        )
        session.add(row)
        await session.flush()
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="usage.alert.create",
            resource_type="usage_alert",
            resource_id=str(row.id),
            details={
                "threshold": float(row.threshold_usd),
                "method": row.method,
            },
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
        return {"data": _alert_to_dict(row)}

    if payload.action == "update":
        if payload.alert is None or payload.alert.id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": {
                        "code": "usage.alert.missing_id",
                        "message": "'alert' with 'id' is required for update.",
                    }
                },
            )
        try:
            alert_uuid = uuid.UUID(payload.alert.id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": {
                        "code": "usage.alert.invalid_id",
                        "message": "Alert id is not a valid UUID.",
                    }
                },
            ) from exc
        row = (
            await session.scalars(select(UsageAlert).where(UsageAlert.id == alert_uuid))
        ).one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": {
                        "code": "usage.alert.not_found",
                        "message": "Alert not found",
                    }
                },
            )
        row.threshold_usd = Decimal(str(payload.alert.threshold))
        row.method = payload.alert.method
        row.target = payload.alert.target
        row.enabled = payload.alert.enabled
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="usage.alert.update",
            resource_type="usage_alert",
            resource_id=str(row.id),
            details={
                "threshold": float(row.threshold_usd),
                "method": row.method,
                "enabled": row.enabled,
            },
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
        return {"data": _alert_to_dict(row)}

    # delete
    if payload.alertId is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "usage.alert.missing_id",
                    "message": "'alertId' is required for delete action.",
                }
            },
        )
    try:
        alert_uuid = uuid.UUID(payload.alertId)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "usage.alert.invalid_id",
                    "message": "Alert id is not a valid UUID.",
                }
            },
        ) from exc
    row = (
        await session.scalars(select(UsageAlert).where(UsageAlert.id == alert_uuid))
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "usage.alert.not_found", "message": "Alert not found"}},
        )
    await session.delete(row)
    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="usage.alert.delete",
        resource_type="usage_alert",
        resource_id=str(alert_uuid),
        details={},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return {"data": {"id": str(alert_uuid), "deleted": True}}


# Silence unused import warnings that some linters emit on conditional branches.
_ = case


__all__ = ["router"]
