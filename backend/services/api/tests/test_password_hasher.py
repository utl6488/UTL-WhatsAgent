"""PasswordHasher: happy path + wrong password + malformed hash + rehash detection."""

from __future__ import annotations

from app.security.password import PasswordHasher


def test_hash_then_verify_roundtrip() -> None:
    hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    hashed = hasher.hash("hunter2")
    assert hashed.startswith("$argon2")
    assert hasher.verify(hashed, "hunter2") is True


def test_wrong_password_returns_false_not_raise() -> None:
    hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    hashed = hasher.hash("hunter2")
    assert hasher.verify(hashed, "wrong") is False


def test_malformed_hash_returns_false() -> None:
    hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    assert hasher.verify("not-an-argon2-hash", "hunter2") is False


def test_needs_rehash_flips_when_tuning_changes() -> None:
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    hashed = weak.hash("hunter2")

    stronger = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)
    assert stronger.needs_rehash(hashed) is True
    assert weak.needs_rehash(hashed) is False
