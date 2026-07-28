"""Phase 12 — rate-limit middleware enforces plan.limits.api_rpm.

The middleware is tested in isolation against a minimal FastAPI app so we don't have
to reason about Starlette's rule that `add_middleware` can only run before the app's
middleware stack is built. Test-double Redis stands in for real Redis.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

import pytest
from app.db import engine as _db_engine_module
from app.deps import db as _deps_db_module
from app.deps.auth import AuthenticatedUser, get_current_user
from app.deps.services import (
    get_auth_service,
    get_jwt_service,
    get_password_hasher,
    get_refresh_token_service,
    get_system_session,
)
from app.middleware.rate_limit import RateLimitMiddleware
from app.security.jwt import JWTService
from app.security.password import PasswordHasher
from app.services.auth_service import AuthService
from app.services.refresh_token_service import RefreshTokenService
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.models import BillingPlan, Subscription


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> str:
        self.store[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return "OK"

    async def incr(self, key: str) -> int:
        current = int(self.store.get(key, "0")) + 1
        self.store[key] = str(current)
        return current

    async def expire(self, key: str, seconds: int) -> int:
        if key in self.store:
            self.ttls[key] = seconds
            return 1
        return 0


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _attach_plan(
    session_factory: Any, company_id: uuid.UUID, rpm: int, plan_code: str = "free"
) -> None:
    async with session_factory() as session:
        plan = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == plan_code))
        ).one_or_none()
        if plan is None:
            plan = BillingPlan(
                code=plan_code, name=plan_code.title(), price_usd_month=Decimal(0)
            )
            session.add(plan)
            await session.flush()
        plan.limits = {"api_rpm": rpm}
        await session.execute(
            Subscription.__table__.delete().where(Subscription.company_id == company_id)
        )
        session.add(
            Subscription(
                company_id=company_id,
                plan_id=plan.id,
                status="active",
                current_period_start=datetime.now(UTC),
                current_period_end=datetime.now(UTC) + timedelta(days=30),
            )
        )
        await session.commit()


@pytest.fixture
def rate_limited_client(
    session_factory: async_sessionmaker[AsyncSession],
    auth_service: AuthService,
    jwt_service: JWTService,
    refresh_service: RefreshTokenService,
    _hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, FakeRedis]]:
    """Build a minimal FastAPI app with the auth router + rate-limit middleware."""

    monkeypatch.setattr(_db_engine_module, "get_session_factory", lambda: session_factory)
    monkeypatch.setattr(_deps_db_module, "get_session_factory", lambda: session_factory)

    from app.api.v1.auth.router import router as auth_router

    fake = FakeRedis()
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        redis=fake,
        session_factory=session_factory,
        jwt_service=jwt_service,
    )
    app.include_router(auth_router, prefix="/api/v1")

    @app.get("/api/v1/echo")
    async def _echo(
        user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        return {"ok": "true", "user_id": str(user.user_id)}

    async def _system_session_dep() -> AsyncIterator[AsyncSession]:
        session = session_factory()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    app.dependency_overrides[get_system_session] = _system_session_dep
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_jwt_service] = lambda: jwt_service
    app.dependency_overrides[get_refresh_token_service] = lambda: refresh_service
    app.dependency_overrides[get_password_hasher] = lambda: _hasher

    @app.get("/healthz")
    async def _healthz() -> dict[str, str]:
        return {"status": "ok"}

    with TestClient(app) as client:
        yield client, fake


async def test_rate_limit_allows_up_to_rpm_and_blocks_the_next(
    rate_limited_client: tuple[TestClient, FakeRedis],
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    client, _fake = rate_limited_client
    await _attach_plan(session_factory, seeded["company_id"], rpm=3)

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    codes = [client.get("/api/v1/echo", headers=_hdr(token)).status_code for _ in range(3)]
    assert codes == [200, 200, 200]
    blocked = client.get("/api/v1/echo", headers=_hdr(token))
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["error"]["code"] == "ratelimit.exceeded"
    assert blocked.headers["Retry-After"] == "60"


async def test_rate_limit_skips_healthz(
    rate_limited_client: tuple[TestClient, FakeRedis],
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    client, _fake = rate_limited_client
    await _attach_plan(session_factory, seeded["company_id"], rpm=1)

    for _ in range(10):
        assert client.get("/healthz").status_code == 200


async def test_rate_limit_no_cap_when_plan_unset(
    rate_limited_client: tuple[TestClient, FakeRedis],
    seeded: dict[str, Any],
) -> None:
    """No subscription (or api_rpm=0) → treated as unlimited."""

    client, _fake = rate_limited_client
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    for _ in range(10):
        resp = client.get("/api/v1/echo", headers=_hdr(token))
        assert resp.status_code == 200


async def test_rate_limit_falls_open_when_redis_incr_raises(
    session_factory: async_sessionmaker[AsyncSession],
    auth_service: AuthService,
    jwt_service: JWTService,
    refresh_service: RefreshTokenService,
    _hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
    seeded: dict[str, Any],
) -> None:
    """Redis outage must not take the api down — log and allow."""

    monkeypatch.setattr(_db_engine_module, "get_session_factory", lambda: session_factory)
    monkeypatch.setattr(_deps_db_module, "get_session_factory", lambda: session_factory)

    from app.api.v1.auth.router import router as auth_router

    class BrokenRedis(FakeRedis):
        async def incr(self, key: str) -> int:  # type: ignore[override]
            raise RuntimeError("simulated redis outage")

    fake = BrokenRedis()
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        redis=fake,
        session_factory=session_factory,
        jwt_service=jwt_service,
    )
    app.include_router(auth_router, prefix="/api/v1")

    @app.get("/api/v1/echo")
    async def _echo(
        user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        return {"ok": "true", "user_id": str(user.user_id)}

    async def _system_session_dep() -> AsyncIterator[AsyncSession]:
        session = session_factory()
        try:
            yield session
            await session.commit()
        finally:
            await session.close()

    app.dependency_overrides[get_system_session] = _system_session_dep
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_jwt_service] = lambda: jwt_service
    app.dependency_overrides[get_refresh_token_service] = lambda: refresh_service
    app.dependency_overrides[get_password_hasher] = lambda: _hasher

    await _attach_plan(session_factory, seeded["company_id"], rpm=1)

    with TestClient(app) as client:
        token = _login(client, "admin@acme.example.com", seeded["admin_password"])
        # Even at RPM=1, requests keep succeeding because the counter blew up.
        for _ in range(3):
            assert client.get("/api/v1/echo", headers=_hdr(token)).status_code == 200
