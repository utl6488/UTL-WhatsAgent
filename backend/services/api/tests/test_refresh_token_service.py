"""Direct tests for RefreshTokenService rotation + reuse detection.

Uses aiosqlite; rows land in the real `refresh_tokens` table via the model.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select

from app.services.refresh_token_service import (
    RefreshTokenInvalidError,
    RefreshTokenReuseError,
    RefreshTokenService,
)
from utl_shared.models import RefreshToken


async def test_issue_new_family_creates_row(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    uid = uuid.uuid4()
    async with session_factory() as session:
        issued = await refresh_service.issue_new_family(session, user_id=uid)
        await session.commit()

    assert "." in issued.token
    assert issued.family_id is not None

    async with session_factory() as session:
        rows = (await session.scalars(select(RefreshToken))).all()
    assert len(rows) == 1
    assert rows[0].user_id == uid
    assert rows[0].revoked_at is None


async def test_rotation_marks_old_used_and_issues_new(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    uid = uuid.uuid4()
    async with session_factory() as session:
        first = await refresh_service.issue_new_family(session, user_id=uid)
        await session.commit()

    async with session_factory() as session:
        second, returned_uid = await refresh_service.rotate(
            session, presented_token=first.token
        )
        await session.commit()

    assert returned_uid == uid
    assert second.family_id == first.family_id
    assert second.token != first.token

    async with session_factory() as session:
        rows = (
            await session.scalars(select(RefreshToken).order_by(RefreshToken.created_at))
        ).all()
    assert len(rows) == 2
    assert rows[0].revoked_at is not None  # old token marked used
    assert rows[1].revoked_at is None  # new token active


async def test_reuse_of_used_token_revokes_entire_family(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    uid = uuid.uuid4()
    async with session_factory() as session:
        first = await refresh_service.issue_new_family(session, user_id=uid)
        await session.commit()

    async with session_factory() as session:
        await refresh_service.rotate(session, presented_token=first.token)
        await session.commit()

    # Replaying `first.token` — already used — must raise and revoke every family row.
    async with session_factory() as session:
        with pytest.raises(RefreshTokenReuseError):
            await refresh_service.rotate(session, presented_token=first.token)
        await session.commit()

    async with session_factory() as session:
        active = (
            await session.scalars(
                select(RefreshToken).where(RefreshToken.revoked_at.is_(None))
            )
        ).all()
    assert active == []


async def test_expired_token_rejected(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    uid = uuid.uuid4()
    async with session_factory() as session:
        issued = await refresh_service.issue_new_family(session, user_id=uid)
        # Simulate expiry.
        row = (
            await session.scalars(select(RefreshToken).where(RefreshToken.jti == issued.jti))
        ).one()
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()

    async with session_factory() as session:
        with pytest.raises(RefreshTokenInvalidError):
            await refresh_service.rotate(session, presented_token=issued.token)


async def test_unknown_token_rejected(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    async with session_factory() as session:
        with pytest.raises(RefreshTokenInvalidError):
            await refresh_service.rotate(session, presented_token="nope.definitely-not-real")


async def test_malformed_token_rejected(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    async with session_factory() as session:
        with pytest.raises(RefreshTokenInvalidError):
            await refresh_service.rotate(session, presented_token="no-dot-here")


async def test_revoke_family_by_token_is_idempotent(
    session_factory: Any, refresh_service: RefreshTokenService
) -> None:
    uid = uuid.uuid4()
    async with session_factory() as session:
        issued = await refresh_service.issue_new_family(session, user_id=uid)
        await session.commit()

    async with session_factory() as session:
        family_id = await refresh_service.revoke_family_by_token(
            session, presented_token=issued.token
        )
        await session.commit()
    assert family_id is not None

    # Second call on the same token — token still exists, family already revoked.
    # We swallow silently rather than trigger reuse detection.
    async with session_factory() as session:
        family_id_again = await refresh_service.revoke_family_by_token(
            session, presented_token=issued.token
        )
        await session.commit()
    assert family_id_again == family_id
