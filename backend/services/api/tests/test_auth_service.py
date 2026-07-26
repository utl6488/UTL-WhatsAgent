"""AuthService: login, refresh rotation, reuse detection, audit hook."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select

from app.services.auth_service import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
)
from app.services.refresh_token_service import RefreshTokenReuseError
from utl_shared.models import AuditLog, User


async def test_login_happy_path_returns_tokens_and_audits(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        result = await auth_service.login(
            session,
            email="admin@acme.example.com",
            password=seeded["admin_password"],
            ip="203.0.113.7",
            user_agent="pytest",
        )
        await session.commit()

    assert result.access_token
    assert "." in result.refresh_token
    assert "kb:read" in result.access_claims.perms
    assert "kb:write" in result.access_claims.perms
    assert result.access_claims.roles == ("admin",)

    async with session_factory() as session:
        audits = (
            await session.scalars(
                select(AuditLog).where(AuditLog.action == "auth.login")
            )
        ).all()
    assert len(audits) == 1
    assert audits[0].actor_user_id == seeded["admin_user_id"]
    assert audits[0].company_id == seeded["company_id"]
    assert audits[0].ip == "203.0.113.7"

    async with session_factory() as session:
        user = await session.get(User, seeded["admin_user_id"])
    assert user is not None
    assert user.last_login_at is not None


async def test_login_wrong_password_raises(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        with pytest.raises(InvalidCredentialsError):
            await auth_service.login(
                session, email="admin@acme.example.com", password="nope"
            )


async def test_login_unknown_email_raises(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        with pytest.raises(InvalidCredentialsError):
            await auth_service.login(
                session, email="ghost@acme.example.com", password="whatever"
            )


async def test_login_invited_user_blocked(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        with pytest.raises(InactiveUserError):
            await auth_service.login(
                session, email="invited@acme.example.com", password="some-pass"
            )


async def test_refresh_rotation_returns_new_token(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        first = await auth_service.login(
            session, email="admin@acme.example.com", password=seeded["admin_password"]
        )
        await session.commit()

    async with session_factory() as session:
        rotated = await auth_service.refresh(session, refresh_token=first.refresh_token)
        await session.commit()

    assert rotated.refresh_token != first.refresh_token
    assert rotated.access_token != first.access_token


async def test_refresh_reuse_revokes_family_and_audits(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        first = await auth_service.login(
            session, email="admin@acme.example.com", password=seeded["admin_password"]
        )
        await session.commit()

    # First rotation legitimately consumes the initial token.
    async with session_factory() as session:
        await auth_service.refresh(session, refresh_token=first.refresh_token)
        await session.commit()

    # Presenting the initial token again = reuse → whole family revoked + audit.
    async with session_factory() as session:
        with pytest.raises(RefreshTokenReuseError):
            await auth_service.refresh(session, refresh_token=first.refresh_token)
        await session.commit()

    async with session_factory() as session:
        audits = (
            await session.scalars(
                select(AuditLog).where(AuditLog.action == "auth.refresh.reuse_detected")
            )
        ).all()
    assert len(audits) == 1


async def test_logout_revokes_family_and_audits(
    session_factory: Any, seeded: dict[str, Any], auth_service: AuthService
) -> None:
    async with session_factory() as session:
        issued = await auth_service.login(
            session, email="admin@acme.example.com", password=seeded["admin_password"]
        )
        await session.commit()

    async with session_factory() as session:
        await auth_service.logout(
            session,
            refresh_token=issued.refresh_token,
            actor_user_id=issued.access_claims.sub,
            company_id=issued.access_claims.company_id,
        )
        await session.commit()

    async with session_factory() as session:
        audits = (
            await session.scalars(
                select(AuditLog).where(AuditLog.action == "auth.logout")
            )
        ).all()
    assert len(audits) == 1
