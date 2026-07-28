"""/analytics — tenant-facing dashboard endpoints (Phase 12).

Reads pre-aggregated rollup tables when possible so a dashboard load is a single
tenant-scoped index scan, not a re-aggregation of the fact tables. Endpoints that
don't have a source of truth yet (`csat`, `intents`) return an empty series plus a
`note` field so the frontend can distinguish "zero data" from "capability not enabled".
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import (
    Conversation,
    Message,
    UsageDailyRollup,
    User,
)
from utl_shared.models.enums import (
    ConversationStatus,
    MessageDirection,
    MessageSenderType,
)

from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _window_days(days: int) -> tuple[date, date]:
    end = datetime.now(UTC).date()
    start = end - timedelta(days=days - 1)
    return start, end


@router.get("/overview", dependencies=[Depends(require("analytics:read"))])
async def analytics_overview(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> dict[str, Any]:
    """Top-line KPIs for the last N days from the rollup table + live conv state."""

    start, end = _window_days(days)
    rows = (
        await session.execute(
            select(
                func.coalesce(func.sum(UsageDailyRollup.messages_in), 0),
                func.coalesce(func.sum(UsageDailyRollup.messages_out), 0),
                func.coalesce(func.sum(UsageDailyRollup.conversations_opened), 0),
                func.coalesce(func.sum(UsageDailyRollup.conversations_resolved), 0),
                func.coalesce(func.sum(UsageDailyRollup.handoff_count), 0),
                func.coalesce(func.sum(UsageDailyRollup.llm_calls), 0),
                func.coalesce(func.sum(UsageDailyRollup.llm_cost_usd), 0),
            ).where(
                UsageDailyRollup.company_id == user.company_id,
                UsageDailyRollup.day >= start,
                UsageDailyRollup.day <= end,
            )
        )
    ).one()

    (msg_in, msg_out, opened, resolved, handoffs, llm_calls, llm_cost) = rows

    active_conversations = int(
        (
            await session.execute(
                select(func.count(Conversation.id)).where(
                    Conversation.status.in_(
                        [
                            ConversationStatus.BOT,
                            ConversationStatus.HANDOFF_PENDING,
                            ConversationStatus.HUMAN,
                        ]
                    ),
                )
            )
        ).scalar_one()
        or 0
    )

    total_msgs = int(msg_in) + int(msg_out)
    deflection_rate = 0.0
    if int(opened) > 0:
        deflection_rate = 1.0 - (int(handoffs) / int(opened))

    return {
        "window_days": days,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "messages_total": total_msgs,
        "messages_in": int(msg_in),
        "messages_out": int(msg_out),
        "conversations_opened": int(opened),
        "conversations_resolved": int(resolved),
        "conversations_active": active_conversations,
        "handoff_count": int(handoffs),
        "deflection_rate": round(max(0.0, deflection_rate), 4),
        "llm_calls": int(llm_calls),
        "llm_cost_usd": float(Decimal(llm_cost or 0)),
    }


@router.get("/volume", dependencies=[Depends(require("analytics:read"))])
async def analytics_volume(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 14,
) -> dict[str, Any]:
    """Per-day inbound/outbound counts from `usage_daily_rollup`."""

    start, end = _window_days(days)
    rows = (
        await session.execute(
            select(UsageDailyRollup)
            .where(
                UsageDailyRollup.company_id == user.company_id,
                UsageDailyRollup.day >= start,
                UsageDailyRollup.day <= end,
            )
            .order_by(UsageDailyRollup.day)
        )
    ).scalars().all()

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "items": [
            {
                "day": row.day.isoformat(),
                "messages_in": row.messages_in,
                "messages_out": row.messages_out,
            }
            for row in rows
        ],
    }


@router.get("/resolution", dependencies=[Depends(require("analytics:read"))])
async def analytics_resolution(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> dict[str, Any]:
    """Opened vs resolved vs handoff counts per day, plus a summary ratio."""

    start, end = _window_days(days)
    rows = (
        await session.execute(
            select(UsageDailyRollup)
            .where(
                UsageDailyRollup.company_id == user.company_id,
                UsageDailyRollup.day >= start,
                UsageDailyRollup.day <= end,
            )
            .order_by(UsageDailyRollup.day)
        )
    ).scalars().all()

    total_opened = sum(r.conversations_opened for r in rows)
    total_resolved = sum(r.conversations_resolved for r in rows)
    total_handoff = sum(r.handoff_count for r in rows)

    resolution_rate = 0.0
    if total_opened > 0:
        resolution_rate = total_resolved / total_opened
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "items": [
            {
                "day": row.day.isoformat(),
                "opened": row.conversations_opened,
                "resolved": row.conversations_resolved,
                "handoffs": row.handoff_count,
            }
            for row in rows
        ],
        "totals": {
            "opened": total_opened,
            "resolved": total_resolved,
            "handoffs": total_handoff,
            "resolution_rate": round(resolution_rate, 4),
        },
    }


@router.get("/csat", dependencies=[Depends(require("analytics:read"))])
async def analytics_csat(
    _user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> dict[str, Any]:
    """CSAT stub — capability not enabled yet.

    The endpoint exists so the frontend can be wired for it now; when CSAT collection
    lands (post-Phase 14 per the ship checklist) this route swaps to real data without
    a URL change.
    """

    start, end = _window_days(days)
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "items": [],
        "note": "csat collection is not enabled yet — endpoint returns an empty series",
    }


@router.get("/agents", dependencies=[Depends(require("analytics:read"))])
async def analytics_agents(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> dict[str, Any]:
    """Per-agent reply counts + last-reply timestamp over the window.

    Agent identity is carried on `Conversation.assigned_agent_id` (there's no
    `Message.sender_user_id` yet), so we attribute every agent-authored message to
    whichever agent currently owns its conversation. That's a defensible aggregate
    for the dashboard; a `sender_user_id` column can slot in later without breaking
    the response shape.
    """

    start_dt = datetime.now(UTC) - timedelta(days=days)
    rows = (
        await session.execute(
            select(
                Conversation.assigned_agent_id.label("agent_id"),
                func.count(Message.id).label("replies"),
                func.max(Message.created_at).label("last_reply_at"),
            )
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Message.company_id == user.company_id,
                Message.sender_type == MessageSenderType.AGENT,
                Message.direction == MessageDirection.OUTBOUND,
                Message.created_at >= start_dt,
            )
            .group_by(Conversation.assigned_agent_id)
        )
    ).all()

    agent_ids = [r.agent_id for r in rows if r.agent_id is not None]
    name_by_id: dict[Any, str] = {}
    if agent_ids:
        name_rows = (
            await session.execute(
                select(User.id, User.full_name, User.email).where(User.id.in_(agent_ids))
            )
        ).all()
        for uid, full_name, email in name_rows:
            name_by_id[uid] = full_name or email

    return {
        "window_days": days,
        "items": [
            {
                "agent_id": str(r.agent_id) if r.agent_id is not None else None,
                "agent_name": name_by_id.get(r.agent_id),
                "replies": int(r.replies),
                "last_reply_at": r.last_reply_at.isoformat() if r.last_reply_at else None,
            }
            for r in rows
        ],
    }


@router.get("/intents", dependencies=[Depends(require("analytics:read"))])
async def analytics_intents(
    _user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _session: Annotated[AsyncSession, Depends(get_tenant_session)],
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> dict[str, Any]:
    """Intent-classification stub — pipeline node not built yet.

    The LangGraph pipeline currently ships without an intent-classification node
    (see backend/PLAN.md §7). Adding one is a future-phase change; this endpoint
    exists so the dashboard can be wired now.
    """

    start, end = _window_days(days)
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "items": [],
        "note": "intent classification is not enabled in the pipeline yet",
    }


__all__ = ["router"]
