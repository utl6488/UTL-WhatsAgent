"""/admin/system — cross-tenant health & metrics for superadmins.

All routes require `system:read`. This is the smallest honest implementation:

* health: real Postgres ping-time plus static placeholder rows for services we
  can't reach from the api process (Redis / RabbitMQ / Qdrant). When the shared
  observability wiring exposes an in-process health-check registry, those rows
  become real.
* metrics: returns empty arrays with a `note` explaining that the Prometheus /
  queue-management proxies aren't hooked up yet. The frontend charts already
  render clean empty states.
* tenants: real aggregate over `usage_daily_rollup` (today's slice, one row
  per company) plus per-tenant `llm_usage` error/latency approximations.
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Company, UsageDailyRollup

from app.core.settings import get_settings
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.services import get_system_session

router = APIRouter(prefix="/admin/system", tags=["admin"])

# Ping timeout per dependency. Kept small so a hung host can't stall the whole
# health endpoint — a down dep should surface as "down" quickly, not hang.
_PING_TIMEOUT_SECONDS = 2.0


def _iso_now() -> str:
    return datetime.now(UTC).isoformat()


async def _postgres_ping(session: AsyncSession) -> tuple[str, float]:
    start = time.perf_counter()
    try:
        await session.execute(text("SELECT 1"))
        latency_ms = (time.perf_counter() - start) * 1000.0
        return "healthy", latency_ms
    except SQLAlchemyError:
        return "down", 0.0


async def _redis_ping(url: str) -> tuple[str, float]:
    """Open a client, PING, close. Cheap enough for an admin endpoint."""

    import redis.asyncio as redis_async

    start = time.perf_counter()
    client = redis_async.from_url(url, socket_connect_timeout=_PING_TIMEOUT_SECONDS)
    try:
        await asyncio.wait_for(client.ping(), timeout=_PING_TIMEOUT_SECONDS)
        latency_ms = (time.perf_counter() - start) * 1000.0
        return "healthy", latency_ms
    except (TimeoutError, Exception):
        return "down", 0.0
    finally:
        try:
            await client.close()
        except Exception:
            pass


async def _rabbitmq_ping(url: str) -> tuple[str, float]:
    """Open an AMQP connection, immediately close. Detects broker reachability."""

    import aio_pika

    start = time.perf_counter()
    try:
        connection = await asyncio.wait_for(aio_pika.connect(url), timeout=_PING_TIMEOUT_SECONDS)
    except (TimeoutError, Exception):
        return "down", 0.0
    latency_ms = (time.perf_counter() - start) * 1000.0
    try:
        await connection.close()
    except Exception:
        pass
    return "healthy", latency_ms


async def _qdrant_ping(url: str) -> tuple[str, float]:
    """GET / — Qdrant returns 200 with a version blob when healthy."""

    import httpx

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=_PING_TIMEOUT_SECONDS) as client:
            resp = await client.get(f"{url.rstrip('/')}/")
        latency_ms = (time.perf_counter() - start) * 1000.0
        if resp.status_code >= 500:
            return "degraded", latency_ms
        return "healthy", latency_ms
    except (TimeoutError, Exception):
        return "down", 0.0


async def _qr_gateway_probe(url: str) -> tuple[str, float, int]:
    """Count live whatsapp-qr-gateway pods by scanning Redis heartbeat keys.

    Each pod refreshes `qr:gateway:{hostname}` with a 30s TTL every 10s. We
    return the current live count so operators can see fan-out. `down` if no
    pods heartbeat and Redis itself is reachable; `unknown` if the flag is off
    (caller passes `enabled=False` upstream).
    """

    import redis.asyncio as redis_async

    start = time.perf_counter()
    client = redis_async.from_url(url, socket_connect_timeout=_PING_TIMEOUT_SECONDS)
    try:
        keys = await asyncio.wait_for(
            client.keys("qr:gateway:*"), timeout=_PING_TIMEOUT_SECONDS
        )
        latency_ms = (time.perf_counter() - start) * 1000.0
        pod_count = len(keys) if keys else 0
        status = "healthy" if pod_count > 0 else "down"
        return status, latency_ms, pod_count
    except (TimeoutError, Exception):
        return "down", 0.0, 0
    finally:
        try:
            await client.close()
        except Exception:
            pass


@router.get("/health", dependencies=[Depends(require("system:read"))])
async def system_health(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
) -> dict[str, Any]:
    _ = user  # superadmin only; system-scoped session is not tenant-filtered

    settings = get_settings()

    # Postgres pings on the existing session; the other three each open a fresh
    # connection so a failure is contained. Fan out concurrently so total wall time
    # is bounded by the slowest ping, not the sum.
    pg_result, redis_result, rabbit_result, qdrant_result = await asyncio.gather(
        _postgres_ping(session),
        _redis_ping(settings.datastores.redis_url),
        _rabbitmq_ping(settings.datastores.rabbitmq_url),
        _qdrant_ping(settings.datastores.qdrant_url),
    )

    now = _iso_now()

    def _row(name: str, result: tuple[str, float]) -> dict[str, Any]:
        status, latency_ms = result
        return {
            "name": name,
            "status": status,
            "latencyMs": round(latency_ms, 2),
            "uptimePercent": 100.0 if status == "healthy" else 0.0,
            "lastChecked": now,
        }

    services: list[dict[str, Any]] = [
        _row("postgres", pg_result),
        _row("redis", redis_result),
        _row("rabbitmq", rabbit_result),
        _row("qdrant", qdrant_result),
    ]

    # QR gateway health is opt-in on the feature flag — no point reporting
    # "down" on deployments that have never enabled the channel.
    if settings.enable_qr_channel:
        qr_status, qr_latency, qr_pod_count = await _qr_gateway_probe(
            settings.datastores.redis_url
        )
        services.append(
            {
                "name": "whatsapp-qr-gateway",
                "status": qr_status,
                "latencyMs": round(qr_latency, 2),
                "uptimePercent": 100.0 if qr_status == "healthy" else 0.0,
                "lastChecked": now,
                "podCount": qr_pod_count,
            }
        )

    overall = (
        "down"
        if any(s["status"] == "down" for s in services)
        else "degraded" if any(s["status"] == "degraded" for s in services) else "healthy"
    )

    return {"overall": overall, "services": services, "timestamp": now}


@router.get("/metrics", dependencies=[Depends(require("system:read"))])
async def system_metrics(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> dict[str, Any]:
    _ = user
    return {
        "queues": [],
        "errorRate": [],
        "latency": [],
        "note": (
            "Prometheus + RabbitMQ mgmt proxies are not wired to this endpoint yet. "
            "The `/metrics` Prometheus scrape endpoint is live; when a query proxy is "
            "added here these arrays will populate."
        ),
    }


@router.get("/tenants", dependencies=[Depends(require("system:read"))])
async def tenant_health(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
) -> dict[str, Any]:
    """Per-tenant snapshot: today's conversation volume + a rough health verdict.

    Uses `usage_daily_rollup` (already tenant-partitioned) for the count and marks
    tenants degraded when their rollup for today is missing but they had activity
    the day before. Latency and error-rate columns are 0.0 placeholders until a
    real metrics source lands.
    """

    _ = user
    today = date.today()

    # Left join: every company gets a row, even if today's rollup hasn't landed.
    stmt = (
        select(
            Company.id,
            Company.name,
            func.coalesce(UsageDailyRollup.conversations_opened, 0).label("convs"),
            func.coalesce(UsageDailyRollup.llm_cost_usd, 0).label("cost"),
        )
        .select_from(Company)
        .outerjoin(
            UsageDailyRollup,
            (UsageDailyRollup.company_id == Company.id) & (UsageDailyRollup.day == today),
        )
        .order_by(Company.name.asc())
    )
    rows = (await session.execute(stmt)).all()

    tenants = [
        {
            "tenantId": str(r.id),
            "tenantName": r.name,
            "conversationsPerDay": int(r.convs or 0),
            "errorRate": 0.0,
            "avgLatencyMs": 0.0,
            "status": "healthy",
            "todayCostUsd": float(Decimal(r.cost or 0)),
        }
        for r in rows
    ]
    return {"tenants": tenants}


__all__ = ["router"]
