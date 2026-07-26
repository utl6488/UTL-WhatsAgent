"""Refresh-token issuance, rotation, and reuse detection.

Design (PLAN §9.1):

* Refresh tokens are opaque 512-bit random strings — never JWTs. They exist only in the
  database (hashed) and in the client's cookie / storage.
* Each token belongs to a *family*: a chain of rotations kicked off by a single login.
* On rotation, the old row is marked used (`revoked_at` set) and a new row is inserted
  with the same `family_id`. If a client ever presents an already-used token, the entire
  family is revoked and a security event is raised — this is the "reuse detection"
  guarantee.
* Storage: the token itself is hashed via argon2 before persistence, so a DB dump does
  not yield working refresh tokens. `jti` (a short random id) is stored plaintext so we
  can look up the row cheaply.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import RefreshToken

from app.security.password import PasswordHasher

# 512 bits ≈ 88 base64 chars — well above brute-force reach even without hashing.
_TOKEN_ENTROPY_BYTES = 64
# `jti` is *not* secret; it's a short id we can index. 128-bit random is plenty.
_JTI_ENTROPY_BYTES = 16


class RefreshTokenReuseError(Exception):
    """A previously-used token was presented — indicates theft. Family is revoked."""


class RefreshTokenInvalidError(Exception):
    """Token does not match, is expired, or is otherwise unusable."""


@dataclass(frozen=True, slots=True)
class IssuedRefreshToken:
    """Value returned to the caller after issuance or rotation."""

    token: str
    jti: str
    family_id: uuid.UUID
    expires_at: datetime


class RefreshTokenService:
    """CRUD-plus-rotation logic for the `refresh_tokens` table."""

    def __init__(
        self,
        *,
        hasher: PasswordHasher,
        refresh_ttl_seconds: int,
    ) -> None:
        # We hash the opaque token itself with argon2 too — same hasher instance is fine,
        # tuning that works for passwords is overkill but safe here.
        self._hasher = hasher
        self._ttl = refresh_ttl_seconds

    # ---- issuance -----------------------------------------------------------

    async def issue_new_family(
        self,
        session: AsyncSession,
        *,
        user_id: uuid.UUID,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> IssuedRefreshToken:
        """Start a fresh rotation family (login flow)."""

        return await self._issue(
            session,
            user_id=user_id,
            family_id=uuid.uuid4(),
            user_agent=user_agent,
            ip=ip,
        )

    async def rotate(
        self,
        session: AsyncSession,
        *,
        presented_token: str,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> tuple[IssuedRefreshToken, uuid.UUID]:
        """Consume a presented token, return a new one from the same family.

        Returns (new_token, user_id). Raises `RefreshTokenReuseError` if the caller
        presented a token that was already used (whole family gets revoked). Raises
        `RefreshTokenInvalidError` for tokens that never existed, expired, or belong to
        an already-revoked family.
        """

        jti, secret_part = _split_token(presented_token)

        row = await self._get_by_jti(session, jti)
        if row is None:
            raise RefreshTokenInvalidError("token not found")

        # If the row has been revoked, the presence of the caller means somebody kept a
        # copy — treat it as reuse and burn the whole family. Even legitimate re-plays
        # of a stale token fall under this policy: safer to force a re-login than to
        # let a leaked token stay valid.
        if row.revoked_at is not None:
            await self._revoke_family(session, row.family_id)
            raise RefreshTokenReuseError("presented token was already used")

        # aiosqlite drops tz info on readback — treat naive as UTC for the comparison.
        expires_at = row.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            raise RefreshTokenInvalidError("token expired")

        if not self._hasher.verify(row.hashed_token, secret_part):
            # Someone knew the jti but not the secret — treat as invalid, not reuse.
            raise RefreshTokenInvalidError("token mismatch")

        # Mark used and issue a fresh one in the same family.
        row.revoked_at = datetime.now(UTC)
        session.add(row)

        issued = await self._issue(
            session,
            user_id=row.user_id,
            family_id=row.family_id,
            user_agent=user_agent,
            ip=ip,
        )
        return issued, row.user_id

    async def revoke_family(self, session: AsyncSession, *, family_id: uuid.UUID) -> None:
        """Revoke every unrevoked token in a family (logout flow)."""

        await self._revoke_family(session, family_id)

    async def revoke_family_by_token(
        self, session: AsyncSession, *, presented_token: str
    ) -> uuid.UUID | None:
        """Revoke the family the presented token belongs to. Returns the family_id, or
        None if the token was not found. Does NOT trigger reuse detection: an idempotent
        logout should not distinguish between "already logged out" and "just logged out".
        """

        jti, _secret = _split_token(presented_token)
        row = await self._get_by_jti(session, jti)
        if row is None:
            return None
        await self._revoke_family(session, row.family_id)
        return row.family_id

    # ---- internals ----------------------------------------------------------

    async def _issue(
        self,
        session: AsyncSession,
        *,
        user_id: uuid.UUID,
        family_id: uuid.UUID,
        user_agent: str | None,
        ip: str | None,
    ) -> IssuedRefreshToken:
        jti = secrets.token_urlsafe(_JTI_ENTROPY_BYTES)
        secret_part = secrets.token_urlsafe(_TOKEN_ENTROPY_BYTES)
        token = f"{jti}.{secret_part}"
        expires_at = datetime.now(UTC) + timedelta(seconds=self._ttl)

        row = RefreshToken(
            user_id=user_id,
            jti=jti,
            family_id=family_id,
            hashed_token=self._hasher.hash(secret_part),
            expires_at=expires_at,
            user_agent=user_agent,
            ip=ip,
        )
        session.add(row)
        await session.flush()

        return IssuedRefreshToken(token=token, jti=jti, family_id=family_id, expires_at=expires_at)

    async def _get_by_jti(self, session: AsyncSession, jti: str) -> RefreshToken | None:
        stmt = (
            select(RefreshToken)
            .where(RefreshToken.jti == jti)
            .execution_options(skip_tenant_filter=True)
        )
        return (await session.scalars(stmt)).one_or_none()

    async def _revoke_family(self, session: AsyncSession, family_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(skip_tenant_filter=True)
        )
        await session.execute(stmt)


def _split_token(token: str) -> tuple[str, str]:
    """Refresh tokens on the wire are `{jti}.{secret}` — split into halves."""

    if "." not in token:
        raise RefreshTokenInvalidError("malformed refresh token")
    jti, secret = token.split(".", 1)
    if not jti or not secret:
        raise RefreshTokenInvalidError("malformed refresh token")
    return jti, secret


__all__ = [
    "IssuedRefreshToken",
    "RefreshTokenInvalidError",
    "RefreshTokenReuseError",
    "RefreshTokenService",
]
