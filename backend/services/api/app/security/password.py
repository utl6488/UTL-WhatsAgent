"""Argon2id password hashing.

Wraps `argon2-cffi` with parameters read from settings so we can tune once and let
`needs_rehash` upgrade existing hashes on login when the tuning changes (PLAN §9.3).
"""

from __future__ import annotations

from argon2 import PasswordHasher as _Argon2Hasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError


class PasswordHasher:
    """Thin, dependency-free façade over argon2id."""

    def __init__(
        self,
        *,
        time_cost: int = 3,
        memory_cost: int = 64 * 1024,
        parallelism: int = 2,
    ) -> None:
        self._hasher = _Argon2Hasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
        )

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, hashed: str, password: str) -> bool:
        """Return True on match, False on mismatch or malformed hash.

        Never raise on wrong-password; call sites should treat False as "auth failed".
        """

        try:
            return self._hasher.verify(hashed, password)
        except (VerifyMismatchError, InvalidHashError):
            return False

    def needs_rehash(self, hashed: str) -> bool:
        return self._hasher.check_needs_rehash(hashed)


__all__ = ["PasswordHasher"]
