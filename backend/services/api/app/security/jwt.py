"""Access-token issuance & verification.

Claim shape (PLAN §9.1):

    sub          user id (uuid str)
    company_id   tenant id (uuid str)
    roles        list[str] of role names
    perms        list[str] of permission codes
    jti          per-token id (opaque)
    iat, exp     UTC seconds since epoch
    iss          fixed issuer string from settings

Signing algorithm defaults to HS256 for dev; RS256 with KMS-managed keys is a Phase-13
concern (still transparent to this service — swap the `algorithm` + key material).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt


class JWTVerificationError(Exception):
    """Raised for any invalid/expired/malformed access token."""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """Verified access-token claims (post-signature-check)."""

    sub: uuid.UUID
    company_id: uuid.UUID
    roles: tuple[str, ...] = field(default_factory=tuple)
    perms: tuple[str, ...] = field(default_factory=tuple)
    jti: str = ""
    iat: int = 0
    exp: int = 0

    def has_perm(self, perm: str) -> bool:
        return perm in self.perms


class JWTService:
    """Issue + verify HS256/RS256 access tokens.

    The secret / key material is captured at construction — settings changes require a
    fresh instance (which is fine, we build one per app startup).
    """

    def __init__(
        self,
        *,
        secret: str,
        algorithm: str = "HS256",
        issuer: str = "utl-whatsagent",
        access_ttl_seconds: int = 15 * 60,
    ) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self._issuer = issuer
        self._ttl = access_ttl_seconds

    def issue_access_token(
        self,
        *,
        user_id: uuid.UUID,
        company_id: uuid.UUID,
        roles: list[str],
        perms: list[str],
        jti: str | None = None,
        now: datetime | None = None,
    ) -> tuple[str, AccessTokenClaims]:
        issued_at = now or datetime.now(UTC)
        expires_at = issued_at + timedelta(seconds=self._ttl)
        token_id = jti or uuid.uuid4().hex

        payload: dict[str, Any] = {
            "iss": self._issuer,
            "sub": str(user_id),
            "company_id": str(company_id),
            "roles": roles,
            "perms": perms,
            "jti": token_id,
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        encoded = jwt.encode(payload, self._secret, algorithm=self._algorithm)

        claims = AccessTokenClaims(
            sub=user_id,
            company_id=company_id,
            roles=tuple(roles),
            perms=tuple(perms),
            jti=token_id,
            iat=payload["iat"],
            exp=payload["exp"],
        )
        return encoded, claims

    def verify_access_token(self, token: str) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "company_id", "jti"]},
            )
        except jwt.PyJWTError as exc:
            raise JWTVerificationError(str(exc)) from exc

        try:
            return AccessTokenClaims(
                sub=uuid.UUID(payload["sub"]),
                company_id=uuid.UUID(payload["company_id"]),
                roles=tuple(payload.get("roles", [])),
                perms=tuple(payload.get("perms", [])),
                jti=payload["jti"],
                iat=int(payload["iat"]),
                exp=int(payload["exp"]),
            )
        except (KeyError, ValueError) as exc:
            raise JWTVerificationError(f"Malformed token claims: {exc}") from exc


__all__ = ["AccessTokenClaims", "JWTService", "JWTVerificationError"]
