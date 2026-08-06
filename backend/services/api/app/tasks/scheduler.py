"""APScheduler wiring for Phase 12 background jobs.

Runs *in-process* inside the api service — avoids the operational tax of a second
container. If we ever outgrow that (multi-replica api → duplicated job runs), each
job's action is idempotent so the worst case is wasted CPU, not corrupt data. When
that becomes real we swap in a leader-election adapter or split into a dedicated
worker service.

Jobs (all take a `session_factory` closure and iterate tenants via `SystemSession`):

* `refresh_daily_rollups`  — hourly at :07, rebuilds the trailing 2 days.
* `refresh_monthly_rollups` — daily at 01:11 UTC, rebuilds the current month.
* `generate_monthly_invoices` — monthly on day 1 at 02:00 UTC, creates invoices for the
  prior month.
* `roll_llm_usage_partition` — monthly on day 25 at 03:00 UTC, adds the next partition
  for `llm_usage` (Postgres only; no-op on other dialects). Closes the note in
  migration 0008 about a scheduled window roll.

Registering + starting is exposed via `SchedulerRunner`; the FastAPI lifespan hook in
`app.main` owns the runner's lifecycle.
"""

from __future__ import annotations

import uuid
from calendar import monthrange
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.db.session import SystemSession, TenantSession
from utl_shared.models import Company, UsageAlert, UsageMonthlyRollup
from utl_shared.observability import get_logger

from app.analytics.rollups import refresh_daily_rollup, refresh_monthly_rollup
from app.billing.invoice_service import generate_invoice_for_month
from app.services.notification_service import notify

_log = get_logger(__name__)


async def _iter_active_company_ids(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[uuid.UUID]:
    """Yield the id of every non-closed company, in a single SystemSession pass."""

    async with SystemSession(session_factory) as session:
        rows = (await session.scalars(select(Company.id))).all()
    for cid in rows:
        yield cid


def _prior_year_month(now: datetime) -> str:
    if now.month == 1:
        return f"{now.year - 1:04d}-12"
    return f"{now.year:04d}-{now.month - 1:02d}"


def _next_month_bounds(now: datetime) -> tuple[str, str, str]:
    """Return (suffix, start, end) for the month AFTER `now.month`.

    Matches the seed format in migration 0008 so a manual DDL run stays consistent.
    """

    if now.month == 12:
        y, m = now.year + 1, 1
    else:
        y, m = now.year, now.month + 1
    if m == 12:
        ny, nm = y + 1, 1
    else:
        ny, nm = y, m + 1
    return (
        f"{y:04d}_{m:02d}",
        f"{y:04d}-{m:02d}-01 00:00:00+00",
        f"{ny:04d}-{nm:02d}-01 00:00:00+00",
    )


async def refresh_daily_rollups(session_factory: async_sessionmaker[AsyncSession]) -> None:
    _log.info("scheduler.refresh_daily_rollups.start")
    count = 0
    async for company_id in _iter_active_company_ids(session_factory):
        try:
            async with TenantSession(session_factory, company_id) as session:
                await refresh_daily_rollup(session, company_id)
            count += 1
        except Exception as exc:
            _log.exception(
                "scheduler.refresh_daily_rollups.tenant_failed",
                company_id=str(company_id),
                error=str(exc)[:200],
            )
    _log.info("scheduler.refresh_daily_rollups.done", tenants=count)


async def refresh_monthly_rollups(session_factory: async_sessionmaker[AsyncSession]) -> None:
    _log.info("scheduler.refresh_monthly_rollups.start")
    count = 0
    async for company_id in _iter_active_company_ids(session_factory):
        try:
            async with TenantSession(session_factory, company_id) as session:
                await refresh_monthly_rollup(session, company_id)
            count += 1
        except Exception as exc:
            _log.exception(
                "scheduler.refresh_monthly_rollups.tenant_failed",
                company_id=str(company_id),
                error=str(exc)[:200],
            )
    _log.info("scheduler.refresh_monthly_rollups.done", tenants=count)


async def generate_monthly_invoices(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Bill the *prior* calendar month for every tenant. Runs on day 1 by cron."""

    year_month = _prior_year_month(datetime.now(UTC))
    _log.info("scheduler.generate_monthly_invoices.start", year_month=year_month)
    generated = 0
    async for company_id in _iter_active_company_ids(session_factory):
        try:
            # Make sure the monthly rollup for the target month is up-to-date before we
            # bill from it — this closes the race where an end-of-month message lands
            # after the last daily-rollup pass but before the invoice job fires.
            async with TenantSession(session_factory, company_id) as session:
                await refresh_monthly_rollup(session, company_id, year_month=year_month)
            async with TenantSession(session_factory, company_id) as session:
                invoice = await generate_invoice_for_month(
                    session, company_id, year_month=year_month
                )
                if invoice is not None:
                    generated += 1
        except Exception as exc:
            _log.exception(
                "scheduler.generate_monthly_invoices.tenant_failed",
                company_id=str(company_id),
                year_month=year_month,
                error=str(exc)[:200],
            )
    _log.info(
        "scheduler.generate_monthly_invoices.done", year_month=year_month, generated=generated
    )


def _current_year_month(now: datetime) -> str:
    return f"{now.year:04d}-{now.month:02d}"


async def check_usage_alerts(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Fire notifications when a tenant's current-month LLM spend crosses an alert threshold.

    Fires-once semantics per period: `last_fired_at` is only rewritten if it's
    None or was stamped in an earlier calendar month. That means editing an alert
    threshold downward mid-month can re-fire, but crossing the same threshold
    repeatedly cannot.
    """

    now = datetime.now(UTC)
    year_month = _current_year_month(now)
    _log.info("scheduler.check_usage_alerts.start", year_month=year_month)
    fired = 0

    async for company_id in _iter_active_company_ids(session_factory):
        try:
            async with TenantSession(session_factory, company_id) as session:
                rollup = (
                    await session.scalars(
                        select(UsageMonthlyRollup).where(
                            UsageMonthlyRollup.company_id == company_id,
                            UsageMonthlyRollup.year_month == year_month,
                        )
                    )
                ).one_or_none()
                if rollup is None:
                    continue

                current_cost = Decimal(rollup.llm_cost_usd)

                alerts = (
                    await session.scalars(
                        select(UsageAlert).where(
                            UsageAlert.company_id == company_id,
                            UsageAlert.enabled.is_(True),
                        )
                    )
                ).all()

                for alert in alerts:
                    threshold = Decimal(alert.threshold_usd)
                    if current_cost < threshold:
                        continue

                    # Skip if we already fired for this year_month.
                    last = alert.last_fired_at
                    if last is not None:
                        if last.tzinfo is None:
                            last = last.replace(tzinfo=UTC)
                        if _current_year_month(last) == year_month:
                            continue

                    await notify(
                        session,
                        company_id=company_id,
                        user_id=None,
                        type="usage_alert",
                        title=f"Spend crossed ${threshold:.2f} this month",
                        body=(
                            f"Current LLM cost is ${current_cost:.2f} (threshold "
                            f"${threshold:.2f}). Notified via {alert.method} → {alert.target}."
                        ),
                        payload={
                            "alert_id": str(alert.id),
                            "threshold_usd": float(threshold),
                            "current_cost_usd": float(current_cost),
                            "method": alert.method,
                            "target": alert.target,
                            "year_month": year_month,
                        },
                    )
                    alert.last_fired_at = now
                    fired += 1
        except Exception as exc:
            _log.exception(
                "scheduler.check_usage_alerts.tenant_failed",
                company_id=str(company_id),
                error=str(exc)[:200],
            )

    _log.info("scheduler.check_usage_alerts.done", year_month=year_month, fired=fired)


async def roll_llm_usage_partition(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Ensure the next-month partition of `llm_usage` exists. Postgres-only.

    Idempotent: uses `CREATE TABLE IF NOT EXISTS`, so a bounce that re-fires the cron
    is safe.
    """

    async with SystemSession(session_factory) as session:
        bind = session.get_bind()
        if getattr(bind, "dialect", None) and bind.dialect.name != "postgresql":
            _log.info("scheduler.partition_roll.skipped_non_pg")
            return
        suffix, start, end = _next_month_bounds(datetime.now(UTC))
        try:
            await session.execute(
                text(
                    f"CREATE TABLE IF NOT EXISTS llm_usage_{suffix} "
                    f"PARTITION OF llm_usage FOR VALUES FROM ('{start}') TO ('{end}')"
                )
            )
            _log.info("scheduler.partition_roll.ok", suffix=suffix)
        except Exception as exc:
            _log.exception("scheduler.partition_roll.failed", suffix=suffix, error=str(exc)[:200])


class SchedulerRunner:
    """Thin wrapper so main.py's lifespan hook has a simple start/stop pair."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory
        self._scheduler = AsyncIOScheduler(timezone="UTC")
        self._register_jobs()

    def _register_jobs(self) -> None:
        self._scheduler.add_job(
            refresh_daily_rollups,
            trigger=CronTrigger(minute=7),
            args=[self._factory],
            id="refresh_daily_rollups",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        self._scheduler.add_job(
            refresh_monthly_rollups,
            trigger=CronTrigger(hour=1, minute=11),
            args=[self._factory],
            id="refresh_monthly_rollups",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        self._scheduler.add_job(
            generate_monthly_invoices,
            trigger=CronTrigger(day=1, hour=2, minute=0),
            args=[self._factory],
            id="generate_monthly_invoices",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        self._scheduler.add_job(
            roll_llm_usage_partition,
            trigger=CronTrigger(day=25, hour=3, minute=0),
            args=[self._factory],
            id="roll_llm_usage_partition",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        # Hourly at :23 so it doesn't collide with the daily rollup at :07 —
        # the rollup writes fresh cost numbers; the alert check reads them.
        self._scheduler.add_job(
            check_usage_alerts,
            trigger=CronTrigger(minute=23),
            args=[self._factory],
            id="check_usage_alerts",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )

    def start(self) -> None:
        _log.info("scheduler.start", jobs=[j.id for j in self._scheduler.get_jobs()])
        self._scheduler.start()

    def shutdown(self) -> None:
        _log.info("scheduler.shutdown")
        self._scheduler.shutdown(wait=False)


__all__ = [
    "SchedulerRunner",
    "check_usage_alerts",
    "generate_monthly_invoices",
    "refresh_daily_rollups",
    "refresh_monthly_rollups",
    "roll_llm_usage_partition",
]

_ = timedelta  # kept for cron-schedule tweaks in follow-up phases
_ = monthrange
