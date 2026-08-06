"""Password-reset issuance + consumption.

Mirrors `InviteService`: opaque `{jti}.{secret}` on the wire, argon2 hash at rest.
Consumption swaps `users.password_hash` and revokes every outstanding refresh-token
family for the user so an attacker holding a live refresh token loses access.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import PasswordResetToken, RefreshToken, User
from utl_shared.models.enums import UserStatus

from app.security.password import PasswordHasher

_TOKEN_ENTROPY_BYTES = 64
_JTI_ENTROPY_BYTES = 16


class PasswordResetInvalidError(Exception):
    """Presented token is unknown, malformed, or does not match."""


class PasswordResetExpiredError(Exception):
    """Presented token has passed its expiry."""


class PasswordResetAlreadyUsedError(Exception):
    """Presented token was already consumed or revoked."""


@dataclass(frozen=True, slots=True)
class IssuedPasswordReset:
    token: str
    jti: str
    expires_at: datetime
    reset_id: uuid.UUID
    user_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class ConsumedPasswordReset:
    user_id: uuid.UUID
    company_id: uuid.UUID
    email: str


class PasswordResetService:
    """Issue + consume password-reset tokens."""

    def __init__(self, *, hasher: PasswordHasher, ttl_seconds: int) -> None:
        self._hasher = hasher
        self._ttl = ttl_seconds

    async def issue(
        self,
        session: AsyncSession,
        *,
        email: str,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedPasswordReset | None:
        """Mint a reset token for the given email, or return None if no active user
        matches. Callers should NOT signal the caller which branch was taken —
        `/auth/forgot-password` always returns 202 to avoid account enumeration.
        """

        normalized_email = email.strip().lower()
        user = (
            await session.scalars(
                select(User)
                .where(User.email == normalized_email)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if user is None or user.status is not UserStatus.ACTIVE:
            return None

        # Supersede any prior outstanding row so the partial unique index doesn't
        # trip. A user pressing "resend" invalidates the earlier link.
        await session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.consumed_at.is_(None),
                PasswordResetToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        await session.flush()

        jti = secrets.token_urlsafe(_JTI_ENTROPY_BYTES)
        secret_part = secrets.token_urlsafe(_TOKEN_ENTROPY_BYTES)
        row = PasswordResetToken(
            user_id=user.id,
            jti=jti,
            hashed_token=self._hasher.hash(secret_part),
            expires_at=datetime.now(UTC) + timedelta(seconds=self._ttl),
            ip=ip,
            user_agent=user_agent,
        )
        session.add(row)
        await session.flush()

        return IssuedPasswordReset(
            token=f"{jti}.{secret_part}",
            jti=jti,
            expires_at=row.expires_at,
            reset_id=row.id,
            user_id=user.id,
        )

    async def consume(
        self,
        session: AsyncSession,
        *,
        token: str,
        new_password: str,
    ) -> ConsumedPasswordReset:
        jti, secret_part = _split_token(token)

        row = (
            await session.scalars(select(PasswordResetToken).where(PasswordResetToken.jti == jti))
        ).one_or_none()
        if row is None:
            raise PasswordResetInvalidError("reset token not found")
        if row.consumed_at is not None or row.revoked_at is not None:
            raise PasswordResetAlreadyUsedError("reset token already used")

        expires_at = row.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            raise PasswordResetExpiredError("reset token expired")

        if not self._hasher.verify(row.hashed_token, secret_part):
            raise PasswordResetInvalidError("reset token mismatch")

        user = await session.get(User, row.user_id)
        if user is None or user.status is not UserStatus.ACTIVE:
            raise PasswordResetInvalidError("user no longer active")

        user.password_hash = self._hasher.hash(new_password)
        row.consumed_at = datetime.now(UTC)

        # Force re-login everywhere: revoke every unrevoked refresh token for the user.
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
            .execution_options(skip_tenant_filter=True)
        )

        return ConsumedPasswordReset(
            user_id=user.id,
            company_id=user.company_id,
            email=user.email,
        )


def _split_token(token: str) -> tuple[str, str]:
    if "." not in token:
        raise PasswordResetInvalidError("malformed reset token")
    jti, secret = token.split(".", 1)
    if not jti or not secret:
        raise PasswordResetInvalidError("malformed reset token")
    return jti, secret


__all__ = [
    "ConsumedPasswordReset",
    "IssuedPasswordReset",
    "PasswordResetAlreadyUsedError",
    "PasswordResetExpiredError",
    "PasswordResetInvalidError",
    "PasswordResetService",
]
