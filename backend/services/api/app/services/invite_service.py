"""Invite-token issuance + acceptance.

Design mirrors refresh tokens: opaque `{jti}.{secret}` on the wire, argon2 hash at
rest, per-tenant uniqueness on outstanding email invitations.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import InviteToken, Role, User, UserRole
from utl_shared.models.enums import UserStatus

from app.security.password import PasswordHasher

_TOKEN_ENTROPY_BYTES = 64
_JTI_ENTROPY_BYTES = 16


class InviteInvalidError(Exception):
    """Presented invite is unknown, malformed, or does not match."""


class InviteExpiredError(Exception):
    """Presented invite has passed its expiry."""


class InviteAlreadyUsedError(Exception):
    """Presented invite was already accepted or revoked."""


class DuplicateInviteError(Exception):
    """An unaccepted invite for this email already exists in the tenant."""


class UserAlreadyExistsError(Exception):
    """The accept flow tried to create a user that already exists in the tenant."""


@dataclass(frozen=True, slots=True)
class IssuedInvite:
    token: str
    jti: str
    expires_at: datetime
    invite_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class AcceptedInvite:
    user_id: uuid.UUID
    company_id: uuid.UUID
    role_id: uuid.UUID
    email: str


class InviteService:
    """Issue + accept invitations."""

    def __init__(self, *, hasher: PasswordHasher, ttl_seconds: int) -> None:
        self._hasher = hasher
        self._ttl = ttl_seconds

    async def issue(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        email: str,
        role_id: uuid.UUID,
        invited_by: uuid.UUID | None,
    ) -> IssuedInvite:
        normalized_email = email.strip().lower()

        # Reject if the invitee already has a *user* row in this tenant.
        existing_user = (
            await session.scalars(
                select(User)
                .where(User.company_id == company_id, User.email == normalized_email)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if existing_user is not None:
            raise UserAlreadyExistsError(normalized_email)

        # Reject if there's already an outstanding invite for this email in this tenant.
        outstanding = (
            await session.scalars(
                select(InviteToken)
                .where(
                    InviteToken.company_id == company_id,
                    InviteToken.email == normalized_email,
                    InviteToken.accepted_at.is_(None),
                    InviteToken.revoked_at.is_(None),
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if outstanding is not None:
            raise DuplicateInviteError(normalized_email)

        jti = secrets.token_urlsafe(_JTI_ENTROPY_BYTES)
        secret_part = secrets.token_urlsafe(_TOKEN_ENTROPY_BYTES)
        row = InviteToken(
            company_id=company_id,
            email=normalized_email,
            role_id=role_id,
            jti=jti,
            hashed_token=self._hasher.hash(secret_part),
            expires_at=datetime.now(UTC) + timedelta(seconds=self._ttl),
            invited_by=invited_by,
        )
        session.add(row)
        await session.flush()

        return IssuedInvite(
            token=f"{jti}.{secret_part}",
            jti=jti,
            expires_at=row.expires_at,
            invite_id=row.id,
        )

    async def accept(
        self,
        session: AsyncSession,
        *,
        token: str,
        full_name: str | None,
        password: str,
    ) -> AcceptedInvite:
        jti, secret_part = _split_token(token)

        row = (
            await session.scalars(
                select(InviteToken)
                .where(InviteToken.jti == jti)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if row is None:
            raise InviteInvalidError("invite not found")
        if row.accepted_at is not None or row.revoked_at is not None:
            raise InviteAlreadyUsedError("invite already used")

        expires_at = row.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            raise InviteExpiredError("invite expired")

        if not self._hasher.verify(row.hashed_token, secret_part):
            raise InviteInvalidError("invite mismatch")

        # Double-check the tenant doesn't already have this email — could happen if the
        # inviter revoked and re-created before the invitee clicked.
        existing_user = (
            await session.scalars(
                select(User)
                .where(User.company_id == row.company_id, User.email == row.email)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if existing_user is not None:
            raise UserAlreadyExistsError(row.email)

        user = User(
            company_id=row.company_id,
            email=row.email,
            full_name=full_name,
            password_hash=self._hasher.hash(password),
            status=UserStatus.ACTIVE,
        )
        session.add(user)
        await session.flush()

        session.add(UserRole(user_id=user.id, role_id=row.role_id))
        row.accepted_at = datetime.now(UTC)

        return AcceptedInvite(
            user_id=user.id,
            company_id=user.company_id,
            role_id=row.role_id,
            email=user.email,
        )

    async def revoke(
        self, session: AsyncSession, *, invite_id: uuid.UUID, company_id: uuid.UUID
    ) -> bool:
        row = (
            await session.scalars(
                select(InviteToken)
                .where(InviteToken.id == invite_id, InviteToken.company_id == company_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if row is None or row.accepted_at is not None or row.revoked_at is not None:
            return False
        row.revoked_at = datetime.now(UTC)
        return True


def _split_token(token: str) -> tuple[str, str]:
    if "." not in token:
        raise InviteInvalidError("malformed invite token")
    jti, secret = token.split(".", 1)
    if not jti or not secret:
        raise InviteInvalidError("malformed invite token")
    return jti, secret


async def load_role_by_id(
    session: AsyncSession, *, role_id: uuid.UUID, company_id: uuid.UUID
) -> Role | None:
    """Load a role visible to the tenant: either system-wide (`company_id IS NULL`)
    or owned by the tenant."""

    return (
        await session.scalars(
            select(Role)
            .where(
                Role.id == role_id,
                (Role.company_id == company_id) | (Role.company_id.is_(None)),
            )
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()


__all__ = [
    "AcceptedInvite",
    "DuplicateInviteError",
    "InviteAlreadyUsedError",
    "InviteExpiredError",
    "InviteInvalidError",
    "InviteService",
    "IssuedInvite",
    "UserAlreadyExistsError",
    "load_role_by_id",
]
