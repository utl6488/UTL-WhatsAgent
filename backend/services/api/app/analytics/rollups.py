"""Idempotent daily + monthly usage rollup helpers.

Reads the source-of-truth tables (`messages`, `conversations`, `llm_usage`) and
upserts one row per (company, day) or (company, month) into `usage_daily_rollup` /
`usage_monthly_rollup`. Callers pass a `TenantSession` — the aggregations are always
scoped to the caller's `company_id` through the session's filter, so the scheduler
must iterate tenants and open a fresh TenantSession per tenant.

Dialect notes: Postgres has `date_trunc()`, sqlite has `strftime()`. Both branches
are exercised — Postgres in prod, sqlite in unit tests.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import (
    Conversation,
    LlmUsage,
    Message,
    UsageDailyRollup,
    UsageMonthlyRollup,
)
from utl_shared.models.enums import (
    ConversationStatus,
    MessageDirection,
    MessageSenderType,
)


def _dialect(session: AsyncSession) -> str:
    bind = session.get_bind()
    dialect = getattr(bind, "dialect", None)
    return dialect.name if dialect is not None else ""


def _day_bucket(session: AsyncSession, column: Any) -> Any:
    if _dialect(session) == "sqlite":
        return func.strftime("%Y-%m-%d", column)
    return func.date_trunc("day", column)


def _month_bucket(session: AsyncSession, column: Any) -> Any:
    if _dialect(session) == "sqlite":
        return func.strftime("%Y-%m", column)
    return func.to_char(column, "YYYY-MM")


def _coerce_day(value: Any) -> date:
    """Normalize a `date_trunc`/`strftime` bucket to a python `date`."""

    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        # sqlite path: 'YYYY-MM-DD'
        return date.fromisoformat(value[:10])
    raise TypeError(f"unrecognized day bucket type: {type(value)!r}")


async def refresh_daily_rollup(
    session: AsyncSession,
    company_id: uuid.UUID,
    *,
    since: date | None = None,
) -> int:
    """Recompute daily rollup rows for `company_id` from `since` (inclusive) onward.

    Returns the number of (company_id, day) rows written. Idempotent: existing rows
    inside the window are deleted then re-inserted with the freshly computed values.

    `since` defaults to (today - 2 days) so a scheduled run always captures late-arriving
    facts. Widen it in a manual re-run if you're rebuilding a longer window.
    """

    if since is None:
        since = (datetime.now(UTC) - timedelta(days=2)).date()
    since_dt = datetime.combine(since, datetime.min.time(), tzinfo=UTC)

    day_col = _day_bucket(session, Message.created_at).label("day")
    msg_agg = (
        await session.execute(
            select(
                day_col,
                func.sum(
                    case((Message.direction == MessageDirection.INBOUND, 1), else_=0)
                ).label("messages_in"),
                func.sum(
                    case((Message.direction == MessageDirection.OUTBOUND, 1), else_=0)
                ).label("messages_out"),
            )
            .where(
                Message.company_id == company_id,
                Message.created_at >= since_dt,
            )
            .group_by(day_col)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()

    conv_day_col = _day_bucket(session, Conversation.created_at).label("day")
    conv_opened = (
        await session.execute(
            select(conv_day_col, func.count(Conversation.id).label("opened"))
            .where(
                Conversation.company_id == company_id,
                Conversation.created_at >= since_dt,
            )
            .group_by(conv_day_col)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()

    # `closed` conversations are counted by their last_message_at (best proxy for the
    # resolution moment we have today; a proper resolved_at column can slot in later).
    conv_closed_day_col = _day_bucket(session, Conversation.last_message_at).label("day")
    conv_resolved = (
        await session.execute(
            select(conv_closed_day_col, func.count(Conversation.id).label("resolved"))
            .where(
                Conversation.company_id == company_id,
                Conversation.status == ConversationStatus.CLOSED,
                Conversation.last_message_at.is_not(None),
                Conversation.last_message_at >= since_dt,
            )
            .group_by(conv_closed_day_col)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()

    # Handoffs are counted from `messages.sender_type = agent` day-of-first-agent-reply per
    # conversation; approximation is fine for aggregates. The alternative — a dedicated
    # handoff events table — arrives with the Phase 13 observability wiring.
    handoff_day_col = _day_bucket(session, Message.created_at).label("day")
    handoff_agg = (
        await session.execute(
            select(
                handoff_day_col,
                func.count(func.distinct(Message.conversation_id)).label("handoffs"),
            )
            .where(
                Message.company_id == company_id,
                Message.sender_type == MessageSenderType.AGENT,
                Message.created_at >= since_dt,
            )
            .group_by(handoff_day_col)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()

    llm_day_col = _day_bucket(session, LlmUsage.created_at).label("day")
    llm_agg = (
        await session.execute(
            select(
                llm_day_col,
                func.count(LlmUsage.id).label("calls"),
                func.coalesce(func.sum(LlmUsage.cost_usd), 0).label("cost_usd"),
            )
            .where(
                LlmUsage.company_id == company_id,
                LlmUsage.created_at >= since_dt,
            )
            .group_by(llm_day_col)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()

    buckets: dict[date, dict[str, Any]] = {}

    def _slot(day_key: date) -> dict[str, Any]:
        return buckets.setdefault(
            day_key,
            {
                "messages_in": 0,
                "messages_out": 0,
                "conversations_opened": 0,
                "conversations_resolved": 0,
                "handoff_count": 0,
                "llm_calls": 0,
                "llm_cost_usd": Decimal(0),
            },
        )

    for row in msg_agg:
        d = _coerce_day(row.day)
        s = _slot(d)
        s["messages_in"] += int(row.messages_in or 0)
        s["messages_out"] += int(row.messages_out or 0)
    for row in conv_opened:
        d = _coerce_day(row.day)
        _slot(d)["conversations_opened"] += int(row.opened or 0)
    for row in conv_resolved:
        d = _coerce_day(row.day)
        _slot(d)["conversations_resolved"] += int(row.resolved or 0)
    for row in handoff_agg:
        d = _coerce_day(row.day)
        _slot(d)["handoff_count"] += int(row.handoffs or 0)
    for row in llm_agg:
        d = _coerce_day(row.day)
        s = _slot(d)
        s["llm_calls"] += int(row.calls or 0)
        s["llm_cost_usd"] += Decimal(row.cost_usd or 0)

    # Idempotent upsert: drop the window we're rebuilding, then insert the fresh totals.
    await session.execute(
        delete(UsageDailyRollup)
        .where(
            UsageDailyRollup.company_id == company_id,
            UsageDailyRollup.day >= since,
        )
        .execution_options(skip_tenant_filter=True)
    )
    session.add_all(
        UsageDailyRollup(
            company_id=company_id,
            day=day_key,
            **values,
        )
        for day_key, values in sorted(buckets.items())
    )
    await session.flush()
    return len(buckets)


async def refresh_monthly_rollup(
    session: AsyncSession,
    company_id: uuid.UUID,
    *,
    year_month: str | None = None,
) -> str:
    """Recompute the monthly rollup row for `company_id`, defaulting to current UTC month.

    Returns the `year_month` key it wrote. Aggregates directly off the source tables
    (rather than summing daily rollups) so a stale daily rollup doesn't propagate.
    """

    if year_month is None:
        now = datetime.now(UTC)
        year_month = f"{now.year:04d}-{now.month:02d}"
    year = int(year_month[:4])
    month = int(year_month[5:7])
    start = datetime(year, month, 1, tzinfo=UTC)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=UTC)
    else:
        end = datetime(year, month + 1, 1, tzinfo=UTC)

    messages_in = int(
        (
            await session.execute(
                select(func.count(Message.id))
                .where(
                    Message.company_id == company_id,
                    Message.direction == MessageDirection.INBOUND,
                    Message.created_at >= start,
                    Message.created_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
        or 0
    )
    messages_out = int(
        (
            await session.execute(
                select(func.count(Message.id))
                .where(
                    Message.company_id == company_id,
                    Message.direction == MessageDirection.OUTBOUND,
                    Message.created_at >= start,
                    Message.created_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
        or 0
    )
    conversations_opened = int(
        (
            await session.execute(
                select(func.count(Conversation.id))
                .where(
                    Conversation.company_id == company_id,
                    Conversation.created_at >= start,
                    Conversation.created_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
        or 0
    )
    conversations_resolved = int(
        (
            await session.execute(
                select(func.count(Conversation.id))
                .where(
                    Conversation.company_id == company_id,
                    Conversation.status == ConversationStatus.CLOSED,
                    Conversation.last_message_at.is_not(None),
                    Conversation.last_message_at >= start,
                    Conversation.last_message_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
        or 0
    )
    handoff_count = int(
        (
            await session.execute(
                select(func.count(func.distinct(Message.conversation_id)))
                .where(
                    Message.company_id == company_id,
                    Message.sender_type == MessageSenderType.AGENT,
                    Message.created_at >= start,
                    Message.created_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
        or 0
    )
    llm_calls = int(
        (
            await session.execute(
                select(func.count(LlmUsage.id))
                .where(
                    LlmUsage.company_id == company_id,
                    LlmUsage.created_at >= start,
                    LlmUsage.created_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
        or 0
    )
    llm_cost_usd = Decimal(
        (
            await session.execute(
                select(func.coalesce(func.sum(LlmUsage.cost_usd), 0))
                .where(
                    LlmUsage.company_id == company_id,
                    LlmUsage.created_at >= start,
                    LlmUsage.created_at < end,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).scalar_one()
    )

    await session.execute(
        delete(UsageMonthlyRollup)
        .where(
            UsageMonthlyRollup.company_id == company_id,
            UsageMonthlyRollup.year_month == year_month,
        )
        .execution_options(skip_tenant_filter=True)
    )
    session.add(
        UsageMonthlyRollup(
            company_id=company_id,
            year_month=year_month,
            messages_in=messages_in,
            messages_out=messages_out,
            conversations_opened=conversations_opened,
            conversations_resolved=conversations_resolved,
            handoff_count=handoff_count,
            llm_calls=llm_calls,
            llm_cost_usd=llm_cost_usd,
        )
    )
    await session.flush()
    return year_month


__all__ = ["refresh_daily_rollup", "refresh_monthly_rollup"]
