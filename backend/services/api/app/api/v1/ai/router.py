"""/ai routes — tenant-facing AI config (GET, PATCH) + LLM cost analytics."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import (
    DEFAULT_PROMPT_NAME,
    DEFAULT_SYSTEM_MESSAGE,
    AiConfig,
    LlmUsage,
    Prompt,
)

from app.api.v1.ai.schemas import AiConfigResponse, AiConfigUpdateRequest
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.services.audit import record_audit

router = APIRouter(prefix="/ai", tags=["ai"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _get_or_create_config(session: AsyncSession, company_id: uuid.UUID) -> AiConfig:
    """Same lazy-seed behaviour as the worker — the API is often the first caller."""

    existing = (
        await session.scalars(
            select(AiConfig)
            .where(AiConfig.company_id == company_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing is not None:
        return existing

    prompt = (
        await session.scalars(
            select(Prompt)
            .where(Prompt.company_id == company_id, Prompt.name == DEFAULT_PROMPT_NAME)
            .order_by(Prompt.version.desc())
            .execution_options(skip_tenant_filter=True)
        )
    ).first()
    if prompt is None:
        prompt = Prompt(
            company_id=company_id,
            name=DEFAULT_PROMPT_NAME,
            version=1,
            system_message=DEFAULT_SYSTEM_MESSAGE,
        )
        session.add(prompt)
        await session.flush()

    config = AiConfig(company_id=company_id, active_prompt_id=prompt.id)
    session.add(config)
    await session.flush()
    return config


@router.get(
    "/config",
    response_model=AiConfigResponse,
    dependencies=[Depends(require("company:read"))],
)
async def get_ai_config(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> AiConfigResponse:
    row = await _get_or_create_config(session, user.company_id)
    return AiConfigResponse.model_validate(row)


@router.patch(
    "/config",
    response_model=AiConfigResponse,
    dependencies=[Depends(require("company:update"))],
)
async def update_ai_config(
    payload: AiConfigUpdateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> AiConfigResponse:
    row = await _get_or_create_config(session, user.company_id)

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "ai.config.empty", "message": "no fields to update"}},
        )

    for key, value in updates.items():
        setattr(row, key, value)

    await session.flush()
    await session.refresh(row, attribute_names=["created_at", "updated_at"])

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="ai.config.update",
        resource_type="ai_config",
        resource_id=str(row.id),
        details={"fields": sorted(updates.keys())},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    return AiConfigResponse.model_validate(row)


# ---- Analytics ---------------------------------------------------------


@router.get(
    "/analytics/llm-cost",
    dependencies=[Depends(require("analytics:read"))],
)
async def llm_cost_analytics(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 30,
    group_by: Annotated[str, Query(pattern="^(day|model|provider)$")] = "day",
) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)

    if group_by == "day":
        # `date_trunc` is Postgres-native; on sqlite (tests) use `strftime('%Y-%m-%d')`.
        # Both dialects support the SQL `DATE()` cast, but that loses the timezone —
        # this per-dialect variant keeps the timestamp representation the frontend expects.
        bind = session.get_bind()
        dialect_name = getattr(bind, "dialect", None) and bind.dialect.name
        if dialect_name == "sqlite":
            bucket = func.strftime("%Y-%m-%d", LlmUsage.created_at).label("bucket")
        else:
            bucket = func.date_trunc("day", LlmUsage.created_at).label("bucket")
    elif group_by == "model":
        bucket = LlmUsage.model.label("bucket")
    else:
        bucket = LlmUsage.provider.label("bucket")

    stmt = (
        select(
            bucket,
            func.count(LlmUsage.id).label("calls"),
            func.coalesce(func.sum(LlmUsage.total_tokens), 0).label("tokens"),
            func.coalesce(func.sum(LlmUsage.cost_usd), 0).label("cost_usd"),
        )
        .where(
            LlmUsage.company_id == user.company_id,
            LlmUsage.created_at >= since,
        )
        .group_by(bucket)
        .order_by(bucket)
    )
    rows = (await session.execute(stmt.execution_options(skip_tenant_filter=True))).all()

    def _format(v: Any) -> Any:
        if isinstance(v, datetime):
            return v.isoformat()
        return v

    total_cost = Decimal(0)
    items: list[dict[str, Any]] = []
    for row in rows:
        cost = Decimal(row.cost_usd)
        total_cost += cost
        items.append(
            {
                "bucket": _format(row.bucket),
                "calls": int(row.calls),
                "tokens": int(row.tokens),
                "cost_usd": float(cost),
            }
        )
    return {
        "items": items,
        "since": since.isoformat(),
        "group_by": group_by,
        "total_cost_usd": float(total_cost),
    }


__all__ = ["router"]
