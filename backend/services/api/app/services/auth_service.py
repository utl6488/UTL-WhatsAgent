"""Login / refresh / logout orchestration.

Sits above `PasswordHasher`, `JWTService`, and `RefreshTokenService`. Every state-changing
path also writes an `audit_logs` row so the operator can see who logged in from where.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import (
    AuditLog,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from utl_shared.models.enums import UserStatus

from app.security.jwt import AccessTokenClaims, JWTService
from app.security.password import PasswordHasher
from app.services.refresh_token_service import (
    RefreshTokenInvalidError,
    RefreshTokenReuseError,
    RefreshTokenService,
)


class InvalidCredentialsError(Exception):
    """Login attempt with no matching active user or a bad password."""


class InactiveUserError(Exception):
    """User exists but is not in a state that permits login (invited, suspended, ...)."""


@dataclass(frozen=True, slots=True)
class LoginResult:
    """Wrapper for the login response DTO."""

    access_token: str
    refresh_token: str
    access_claims: AccessTokenClaims
    refresh_expires_at: datetime


class AuthService:
    """Login / refresh / logout — the only path that mints access tokens."""

    def __init__(
        self,
        *,
        hasher: PasswordHasher,
        jwt_service: JWTService,
        refresh_service: RefreshTokenService,
    ) -> None:
        self._hasher = hasher
        self._jwt = jwt_service
        self._refresh = refresh_service

    # ---- login --------------------------------------------------------------

    async def login(
        self,
        session: AsyncSession,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> LoginResult:
        user = await _find_user_by_email(session, email)
        if user is None:
            raise InvalidCredentialsError("no such user")
        if user.password_hash is None or not self._hasher.verify(user.password_hash, password):
            raise InvalidCredentialsError("bad password")
        if user.status is not UserStatus.ACTIVE:
            raise InactiveUserError(user.status.value)

        # Rehash on outdated tuning so the DB slowly upgrades to current parameters.
        if self._hasher.needs_rehash(user.password_hash):
            user.password_hash = self._hasher.hash(password)

        roles, perms = await _load_roles_and_perms(session, user.id)

        access_token, claims = self._jwt.issue_access_token(
            user_id=user.id,
            company_id=user.company_id,
            roles=roles,
            perms=perms,
        )
        refresh = await self._refresh.issue_new_family(
            session, user_id=user.id, user_agent=user_agent, ip=ip
        )

        user.last_login_at = datetime.now(UTC)
        session.add(user)

        _emit_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="auth.login",
            resource_type="user",
            resource_id=str(user.id),
            ip=ip,
            user_agent=user_agent,
            details={"jti": claims.jti, "refresh_family_id": str(refresh.family_id)},
        )

        return LoginResult(
            access_token=access_token,
            refresh_token=refresh.token,
            access_claims=claims,
            refresh_expires_at=refresh.expires_at,
        )

    # ---- refresh ------------------------------------------------------------

    async def refresh(
        self,
        session: AsyncSession,
        *,
        refresh_token: str,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> LoginResult:
        try:
            issued, user_id = await self._refresh.rotate(
                session, presented_token=refresh_token, user_agent=user_agent, ip=ip
            )
        except RefreshTokenReuseError:
            # Audit the reuse *and commit* before re-raising: the router will translate
            # the exception into an HTTPException, at which point the request-scoped
            # session dep would otherwise roll back the family revocation.
            await _emit_audit_from_reuse(session, refresh_token, ip=ip, user_agent=user_agent)
            await session.commit()
            raise

        user = await session.get(User, user_id)
        if user is None or user.status is not UserStatus.ACTIVE:
            # If the user was deactivated mid-session, revoke the freshly-issued token too.
            await self._refresh.revoke_family(session, family_id=issued.family_id)
            raise InactiveUserError("user no longer active")

        roles, perms = await _load_roles_and_perms(session, user.id)

        access_token, claims = self._jwt.issue_access_token(
            user_id=user.id,
            company_id=user.company_id,
            roles=roles,
            perms=perms,
        )

        _emit_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="auth.refresh",
            resource_type="user",
            resource_id=str(user.id),
            ip=ip,
            user_agent=user_agent,
            details={"jti": claims.jti, "refresh_family_id": str(issued.family_id)},
        )

        return LoginResult(
            access_token=access_token,
            refresh_token=issued.token,
            access_claims=claims,
            refresh_expires_at=issued.expires_at,
        )

    # ---- logout -------------------------------------------------------------

    async def logout(
        self,
        session: AsyncSession,
        *,
        refresh_token: str,
        actor_user_id: uuid.UUID | None,
        company_id: uuid.UUID | None,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        family_id = await self._refresh.revoke_family_by_token(
            session, presented_token=refresh_token
        )
        if family_id is None or company_id is None or actor_user_id is None:
            return
        _emit_audit(
            session,
            company_id=company_id,
            actor_user_id=actor_user_id,
            action="auth.logout",
            resource_type="user",
            resource_id=str(actor_user_id),
            ip=ip,
            user_agent=user_agent,
            details={"refresh_family_id": str(family_id)},
        )


# ---- helpers ---------------------------------------------------------------


async def _find_user_by_email(session: AsyncSession, email: str) -> User | None:
    stmt = (
        select(User)
        .where(User.email == email.strip().lower())
        .execution_options(skip_tenant_filter=True)
    )
    return (await session.scalars(stmt)).one_or_none()


async def _load_roles_and_perms(
    session: AsyncSession, user_id: uuid.UUID
) -> tuple[list[str], list[str]]:
    """Fetch (role names, permission codes) for a user by walking user_roles →
    role_permissions → permissions. Two small SELECTs, no model relationships needed."""

    roles_stmt = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
        .execution_options(skip_tenant_filter=True)
    )
    role_names = sorted(set((await session.scalars(roles_stmt)).all()))

    perms_stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user_id)
        .execution_options(skip_tenant_filter=True)
    )
    perm_codes = sorted(set((await session.scalars(perms_stmt)).all()))
    return role_names, perm_codes


def _emit_audit(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    ip: str | None,
    user_agent: str | None,
    details: dict[str, object],
) -> None:
    session.add(
        AuditLog(
            company_id=company_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            audit_metadata=details,
            ip=ip,
            user_agent=user_agent,
        )
    )


async def _emit_audit_from_reuse(
    session: AsyncSession,
    presented_token: str,
    *,
    ip: str | None,
    user_agent: str | None,
) -> None:
    """Best-effort audit for a detected reuse event.

    We already know the token is compromised — try to resolve which user + tenant it
    belonged to so the audit row is useful. If we can't (malformed token, orphan row),
    swallow silently rather than break the reuse-detection response.
    """

    from utl_shared.models import RefreshToken

    from app.services.refresh_token_service import _split_token

    try:
        jti, _ = _split_token(presented_token)
    except RefreshTokenInvalidError:
        return

    rt = (
        await session.scalars(
            select(RefreshToken)
            .where(RefreshToken.jti == jti)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if rt is None:
        return
    user = await session.get(User, rt.user_id)
    if user is None:
        return
    _emit_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.id,
        action="auth.refresh.reuse_detected",
        resource_type="user",
        resource_id=str(user.id),
        ip=ip,
        user_agent=user_agent,
        details={"refresh_family_id": str(rt.family_id)},
    )


__all__ = [
    "AuthService",
    "InactiveUserError",
    "InvalidCredentialsError",
    "LoginResult",
]
