"""Per-tenant request rate limit (Phase 12).

Enforces `plan.limits.api_rpm` for each authenticated request as a minute-bucketed
Redis counter keyed on `ratelimit:{company_id}:{minute}`. The plan RPM itself is
cached in Redis for 60s so a single Postgres round-trip serves ~60s of hits.

Skips:

* Unauthenticated paths (`/healthz`, `/readyz`, `/api/v1/auth/*`) — nothing to key on.
* Any request whose JWT can't be decoded — the underlying route will 401 anyway.

Fails open (log-and-allow) if Redis is unreachable so a Redis outage never takes
the api down entirely. The alternative — hard-fail 500 — hurts more than it helps
until we have a proper degraded-mode banner in the dashboard.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.middleware.base import BaseHTTPMiddleware
from utl_shared.db.session import SystemSession
from utl_shared.models import BillingPlan, Subscription
from utl_shared.observability import get_logger

from app.security.jwt import JWTService, JWTVerificationError

_log = get_logger(__name__)

_PLAN_CACHE_TTL_SECONDS = 60


class RedisRateLimitClient:
    """Structural subset of `redis.asyncio.Redis` methods this middleware uses.

    Kept as a plain Protocol-shaped object so tests can inject a dict-backed fake.
    """

    async def get(self, key: str) -> str | bytes | None: ...

    async def set(self, key: str, value: str, ex: int | None = ...) -> Any: ...

    async def incr(self, key: str) -> int: ...

    async def expire(self, key: str, seconds: int) -> Any: ...


_UNAUTH_PATH_PREFIXES: tuple[str, ...] = (
    "/healthz",
    "/readyz",
    "/api/v1/auth/",
)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: Any,
        *,
        redis: RedisRateLimitClient,
        session_factory: async_sessionmaker[Any],
        jwt_service: JWTService,
    ) -> None:
        super().__init__(app)
        self._redis = redis
        self._session_factory = session_factory
        self._jwt_service = jwt_service

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        if any(path.startswith(p) for p in _UNAUTH_PATH_PREFIXES):
            return await call_next(request)

        auth = request.headers.get("authorization") or request.headers.get("Authorization")
        if not auth or not auth.lower().startswith("bearer "):
            return await call_next(request)
        token = auth.split(" ", 1)[1].strip()

        try:
            claims = self._jwt_service.verify_access_token(token)
        except JWTVerificationError:
            return await call_next(request)

        company_id = claims.company_id
        try:
            rpm = await self._resolve_rpm(company_id)
        except Exception as exc:
            _log.warning(
                "ratelimit.plan_lookup_failed",
                company_id=str(company_id),
                error=str(exc)[:200],
            )
            return await call_next(request)

        if rpm <= 0:
            # No plan / unlimited plan → no cap enforced.
            return await call_next(request)

        try:
            allowed, count = await self._register_hit(company_id, rpm=rpm)
        except Exception as exc:
            _log.warning(
                "ratelimit.redis_failure_fail_open",
                company_id=str(company_id),
                error=str(exc)[:200],
            )
            return await call_next(request)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "ratelimit.exceeded",
                        "message": f"Plan limit is {rpm} requests per minute",
                        "details": {"limit_rpm": rpm, "count": count},
                    }
                },
                headers={"Retry-After": "60"},
            )

        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(rpm))
        response.headers.setdefault("X-RateLimit-Used", str(count))
        return response

    async def _resolve_rpm(self, company_id: uuid.UUID) -> int:
        """Return the tenant's plan RPM. Redis-cached (60s) with a Postgres fallback."""

        cache_key = f"ratelimit:plan:{company_id}"
        cached = await self._redis.get(cache_key)
        if cached is not None:
            try:
                return int(cached)
            except (ValueError, TypeError):
                pass  # corrupt entry — refresh below

        async with SystemSession(self._session_factory) as session:
            subscription = (
                await session.scalars(
                    select(Subscription).where(
                        Subscription.company_id == company_id,
                        Subscription.status == "active",
                    )
                )
            ).first()
            rpm = 0
            if subscription is not None:
                plan = (
                    await session.scalars(
                        select(BillingPlan).where(BillingPlan.id == subscription.plan_id)
                    )
                ).one_or_none()
                if plan is not None:
                    rpm = int((plan.limits or {}).get("api_rpm") or 0)

        await self._redis.set(cache_key, str(rpm), ex=_PLAN_CACHE_TTL_SECONDS)
        return rpm

    async def _register_hit(
        self, company_id: uuid.UUID, *, rpm: int
    ) -> tuple[bool, int]:
        """Increment the minute counter and return (allowed, current_count)."""

        now = datetime.now(UTC)
        window = f"{now.year:04d}{now.month:02d}{now.day:02d}{now.hour:02d}{now.minute:02d}"
        key = f"ratelimit:{company_id}:{window}"
        count = await self._redis.incr(key)
        if count == 1:
            # First hit in this minute — set the expiry so the key is reclaimed.
            await self._redis.expire(key, 65)
        return (count <= rpm, int(count))


__all__ = ["RateLimitMiddleware", "RedisRateLimitClient"]
