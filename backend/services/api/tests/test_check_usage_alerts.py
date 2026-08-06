"""Usage-alert scheduler tests.

Covers `app.tasks.scheduler.check_usage_alerts`:

* fires once when monthly cost meets the threshold
* does not re-fire in the same month once stamped
* skips disabled alerts
* no-op when cost is under the threshold
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.db.session import TenantSession
from utl_shared.models import Notification, UsageAlert, UsageMonthlyRollup

from app.realtime import get_notification_bus, reset_notification_bus
from app.tasks.scheduler import check_usage_alerts


def _current_year_month() -> str:
    now = datetime.now(UTC)
    return f"{now.year:04d}-{now.month:02d}"


async def _seed_rollup(
    session_factory: async_sessionmaker[AsyncSession],
    company_id: uuid.UUID,
    *,
    cost_usd: str,
) -> None:
    async with session_factory() as session:
        session.add(
            UsageMonthlyRollup(
                company_id=company_id,
                year_month=_current_year_month(),
                messages_in=1,
                messages_out=1,
                conversations_opened=1,
                conversations_resolved=0,
                handoff_count=0,
                llm_calls=1,
                llm_cost_usd=Decimal(cost_usd),
            )
        )
        await session.commit()


async def _seed_alert(
    session_factory: async_sessionmaker[AsyncSession],
    company_id: uuid.UUID,
    *,
    threshold: str,
    enabled: bool = True,
    last_fired_at: datetime | None = None,
) -> uuid.UUID:
    async with session_factory() as session:
        row = UsageAlert(
            company_id=company_id,
            threshold_usd=Decimal(threshold),
            method="email",
            target="ops@example.com",
            enabled=enabled,
            last_fired_at=last_fired_at,
        )
        session.add(row)
        await session.commit()
        return row.id


async def _count_notifications(
    session_factory: async_sessionmaker[AsyncSession],
    company_id: uuid.UUID,
) -> int:
    async with TenantSession(session_factory, company_id) as session:
        rows = (
            await session.scalars(select(Notification).where(Notification.company_id == company_id))
        ).all()
        return len(rows)


@pytest.fixture(autouse=True)
def _reset_bus() -> Any:
    # Notification bus is a process-global — reset between tests so InMemory event
    # lists don't bleed between cases.
    reset_notification_bus()
    yield
    reset_notification_bus()


@pytest.mark.asyncio
async def test_fires_when_cost_crosses_threshold(
    seeded: dict[str, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    company_id = seeded["company_id"]
    await _seed_rollup(session_factory, company_id, cost_usd="15.00")
    alert_id = await _seed_alert(session_factory, company_id, threshold="10.00")

    await check_usage_alerts(session_factory)

    assert await _count_notifications(session_factory, company_id) == 1

    # last_fired_at got stamped.
    async with session_factory() as session:
        row = (await session.scalars(select(UsageAlert).where(UsageAlert.id == alert_id))).one()
        assert row.last_fired_at is not None

    # Bus received the event.
    bus = get_notification_bus()
    assert len(bus.events) == 1  # type: ignore[attr-defined]
    assert bus.events[0].type == "usage_alert"  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_does_not_refire_in_same_month(
    seeded: dict[str, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    company_id = seeded["company_id"]
    await _seed_rollup(session_factory, company_id, cost_usd="15.00")
    await _seed_alert(
        session_factory,
        company_id,
        threshold="10.00",
        last_fired_at=datetime.now(UTC) - timedelta(hours=1),
    )

    await check_usage_alerts(session_factory)

    assert await _count_notifications(session_factory, company_id) == 0


@pytest.mark.asyncio
async def test_skips_disabled_alerts(
    seeded: dict[str, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    company_id = seeded["company_id"]
    await _seed_rollup(session_factory, company_id, cost_usd="15.00")
    await _seed_alert(session_factory, company_id, threshold="10.00", enabled=False)

    await check_usage_alerts(session_factory)

    assert await _count_notifications(session_factory, company_id) == 0


@pytest.mark.asyncio
async def test_no_op_below_threshold(
    seeded: dict[str, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    company_id = seeded["company_id"]
    await _seed_rollup(session_factory, company_id, cost_usd="5.00")
    await _seed_alert(session_factory, company_id, threshold="10.00")

    await check_usage_alerts(session_factory)

    assert await _count_notifications(session_factory, company_id) == 0
