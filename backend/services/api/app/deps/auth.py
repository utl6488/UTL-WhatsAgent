"""Authentication + RBAC dependencies.

`get_current_user` verifies the bearer JWT and returns an `AuthenticatedUser` value.
`require("perm:code")` is a factory returning a dep that 403s if that permission is
not in the token's `perms` claim.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.deps.services import get_jwt_service
from app.security.jwt import AccessTokenClaims, JWTService, JWTVerificationError


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Verified caller identity — derived purely from the JWT, no DB round trip."""

    user_id: uuid.UUID
    company_id: uuid.UUID
    roles: tuple[str, ...]
    perms: tuple[str, ...]
    claims: AccessTokenClaims

    def has_perm(self, perm: str) -> bool:
        return perm in self.perms


_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
) -> AuthenticatedUser:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "auth.token.missing", "message": "Bearer token required"}},
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = jwt_service.verify_access_token(creds.credentials)
    except JWTVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "auth.token.invalid", "message": str(exc)}},
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return AuthenticatedUser(
        user_id=claims.sub,
        company_id=claims.company_id,
        roles=claims.roles,
        perms=claims.perms,
        claims=claims,
    )


async def get_optional_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
) -> AuthenticatedUser | None:
    """For endpoints that behave differently for anonymous vs authenticated callers."""

    if creds is None or creds.scheme.lower() != "bearer":
        return None
    try:
        claims = jwt_service.verify_access_token(creds.credentials)
    except JWTVerificationError:
        return None
    return AuthenticatedUser(
        user_id=claims.sub,
        company_id=claims.company_id,
        roles=claims.roles,
        perms=claims.perms,
        claims=claims,
    )


def require(perm: str) -> Callable[..., Coroutine[None, None, AuthenticatedUser]]:
    """Factory: returns a FastAPI dep that 403s if `perm` isn't in the token."""

    async def _dep(
        user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        if not user.has_perm(perm):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": {
                        "code": "auth.permission.denied",
                        "message": f"Missing required permission: {perm}",
                        "details": {"required": perm},
                    }
                },
            )
        return user

    return _dep


__all__ = [
    "AuthenticatedUser",
    "get_current_user",
    "get_optional_current_user",
    "require",
]
