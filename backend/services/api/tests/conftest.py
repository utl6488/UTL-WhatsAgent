"""Shared fixtures for API tests.

We back the tests with aiosqlite so the suite runs anywhere without Docker. The Phase-2
model refactor made every column type dialect-portable, so `Base.metadata.create_all`
succeeds on sqlite.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import engine as _db_engine_module
from app.deps import db as _deps_db_module
from app.deps.services import (
    get_auth_service,
    get_email_sender,
    get_invite_service,
    get_jwt_service,
    get_password_hasher,
    get_refresh_token_service,
    get_registration_service,
    get_system_session,
)
from app.email.sender import InMemoryEmailSender
from app.main import create_app
from app.security.jwt import JWTService
from app.security.password import PasswordHasher
from app.services.auth_service import AuthService
from app.services.invite_service import InviteService
from app.services.refresh_token_service import RefreshTokenService
from app.services.registration_service import RegistrationService
from utl_shared.db.session import TenantSession
from utl_shared.models import (
    Base,
    BillingPlan,
    Company,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from utl_shared.models.enums import CompanyStatus, UserStatus


# ---- tuning: keep argon2 fast enough that a full test run stays snappy -----
_FAST_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


@pytest.fixture(scope="session")
def _hasher() -> PasswordHasher:
    return _FAST_HASHER


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Fresh aiosqlite DB + schema per test — cheap enough to isolate every test."""

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


# ---- Phase-4 baseline: system roles + full permission catalog seed ---------
# `system_seed` is the shared minimum — every tenant depends on the system roles
# existing (registration relies on `owner`, invites reference `admin`, etc.).


PHASE4_PERMISSIONS: list[str] = [
    "company:read",
    "company:update",
    "user:read",
    "user:invite",
    "user:update",
    "role:manage",
    "permission:read",
    "kb:read",
    "kb:write",
    "conversation:read",
    "conversation:reply",
    "conversation:handoff",
    "analytics:read",
    "billing:read",
    "audit:read",
    "whatsapp:manage",
]

SYSTEM_ROLE_PERMISSIONS: dict[str, list[str]] = {
    "owner": PHASE4_PERMISSIONS,
    "admin": [p for p in PHASE4_PERMISSIONS if p != "billing:read"],
    "agent": [
        "user:read",
        "kb:read",
        "conversation:read",
        "conversation:reply",
        "conversation:handoff",
        "analytics:read",
    ],
    "viewer": [
        "kb:read",
        "conversation:read",
        "analytics:read",
        "billing:read",
    ],
}


@pytest.fixture
async def system_seed(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, Any]:
    """Seed the global permission + system-role catalog (no tenants yet)."""

    async with session_factory() as session:
        perms = {code: Permission(code=code) for code in PHASE4_PERMISSIONS}
        session.add_all(perms.values())
        await session.flush()

        roles: dict[str, Role] = {}
        for name, codes in SYSTEM_ROLE_PERMISSIONS.items():
            role = Role(name=name, is_system=True)
            session.add(role)
            await session.flush()
            roles[name] = role
            for code in codes:
                session.add(
                    RolePermission(role_id=role.id, permission_id=perms[code].id)
                )

        plan = BillingPlan(code="free", name="Free", price_usd_month=0)
        session.add(plan)
        await session.commit()

        return {
            "permission_ids": {c: p.id for c, p in perms.items()},
            "role_ids": {n: r.id for n, r in roles.items()},
            "plan_id": plan.id,
        }


@pytest.fixture
async def seeded(
    session_factory: async_sessionmaker[AsyncSession],
    system_seed: dict[str, Any],
    _hasher: PasswordHasher,
) -> dict[str, Any]:
    """Seed one active tenant with admin + viewer + invited users."""

    company = Company(slug="acme", name="Acme", status=CompanyStatus.ACTIVE)

    admin_user = User(
        email="admin@acme.example.com",
        full_name="Admin Test",
        password_hash=_hasher.hash("correct-horse-battery"),
        status=UserStatus.ACTIVE,
    )
    viewer_user = User(
        email="viewer@acme.example.com",
        full_name="Viewer Test",
        password_hash=_hasher.hash("viewer-password"),
        status=UserStatus.ACTIVE,
    )
    invited_user = User(
        email="invited@acme.example.com",
        full_name="Not Yet",
        password_hash=_hasher.hash("some-pass"),
        status=UserStatus.INVITED,
    )

    async with session_factory() as session:
        session.add(company)
        await session.flush()

        admin_user.company_id = company.id
        viewer_user.company_id = company.id
        invited_user.company_id = company.id

        session.add_all([admin_user, viewer_user, invited_user])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=admin_user.id, role_id=system_seed["role_ids"]["admin"]),
                UserRole(user_id=viewer_user.id, role_id=system_seed["role_ids"]["viewer"]),
            ]
        )
        await session.commit()

    return {
        "company_id": company.id,
        "admin_user_id": admin_user.id,
        "viewer_user_id": viewer_user.id,
        "invited_user_id": invited_user.id,
        "admin_password": "correct-horse-battery",
        "viewer_password": "viewer-password",
        "role_ids": system_seed["role_ids"],
    }


@pytest.fixture
def jwt_service() -> JWTService:
    return JWTService(
        secret="test-secret-32bytes-min-for-hs256-really",
        algorithm="HS256",
        issuer="utl-test",
        access_ttl_seconds=15 * 60,
    )


@pytest.fixture
def refresh_service(_hasher: PasswordHasher) -> RefreshTokenService:
    return RefreshTokenService(hasher=_hasher, refresh_ttl_seconds=30 * 24 * 60 * 60)


@pytest.fixture
def auth_service(
    _hasher: PasswordHasher,
    jwt_service: JWTService,
    refresh_service: RefreshTokenService,
) -> AuthService:
    return AuthService(
        hasher=_hasher,
        jwt_service=jwt_service,
        refresh_service=refresh_service,
    )


@pytest.fixture
def invite_service(_hasher: PasswordHasher) -> InviteService:
    # Short TTL keeps expiry-branch tests fast; every other test comfortably fits.
    return InviteService(hasher=_hasher, ttl_seconds=48 * 3600)


@pytest.fixture
def registration_service(_hasher: PasswordHasher) -> RegistrationService:
    return RegistrationService(hasher=_hasher)


@pytest.fixture
def email_sender() -> InMemoryEmailSender:
    return InMemoryEmailSender()


@pytest.fixture
def app(
    session_factory: async_sessionmaker[AsyncSession],
    auth_service: AuthService,
    jwt_service: JWTService,
    refresh_service: RefreshTokenService,
    invite_service: InviteService,
    registration_service: RegistrationService,
    email_sender: InMemoryEmailSender,
    _hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[FastAPI]:
    """FastAPI app wired to the aiosqlite session factory + fast hasher + in-memory email.

    Rather than override `get_tenant_session` (which has FastAPI-managed sub-deps we'd
    have to re-declare and reason about at test-collection time), we monkey-patch the
    module-level `get_session_factory` so *both* `get_tenant_session` and
    `get_system_session` land on the aiosqlite factory.
    """

    monkeypatch.setattr(_db_engine_module, "get_session_factory", lambda: session_factory)
    # `deps/db.py` did `from app.db.engine import get_session_factory`, so the reference
    # lives in its own module namespace — patch there too.
    monkeypatch.setattr(_deps_db_module, "get_session_factory", lambda: session_factory)

    fastapi_app = create_app()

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

    fastapi_app.dependency_overrides[get_system_session] = _system_session_dep
    fastapi_app.dependency_overrides[get_auth_service] = lambda: auth_service
    fastapi_app.dependency_overrides[get_jwt_service] = lambda: jwt_service
    fastapi_app.dependency_overrides[get_refresh_token_service] = lambda: refresh_service
    fastapi_app.dependency_overrides[get_invite_service] = lambda: invite_service
    fastapi_app.dependency_overrides[get_registration_service] = lambda: registration_service
    fastapi_app.dependency_overrides[get_email_sender] = lambda: email_sender
    fastapi_app.dependency_overrides[get_password_hasher] = lambda: _hasher

    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def not_a_real_uuid() -> uuid.UUID:
    return uuid.UUID("00000000-0000-0000-0000-000000000000")
