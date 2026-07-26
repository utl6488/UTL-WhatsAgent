"""ConversationLocker serializes competing acquires + times out cleanly."""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.locks import ConversationLockError, ConversationLocker


async def test_lock_serializes_two_workers(locker: ConversationLocker) -> None:
    conv_id = uuid.uuid4()
    events: list[str] = []

    async def hold_and_release() -> None:
        async with locker.lock(conv_id):
            events.append("a-locked")
            await asyncio.sleep(0.05)
            events.append("a-released")

    async def follow_up() -> None:
        # Small stagger so the first task grabs the lock first.
        await asyncio.sleep(0.01)
        async with locker.lock(conv_id):
            events.append("b-locked")

    await asyncio.gather(hold_and_release(), follow_up())
    assert events == ["a-locked", "a-released", "b-locked"]


async def test_lock_wait_budget_raises() -> None:
    """A caller that holds the lock past the wait budget causes contenders to raise."""

    from tests.conftest import FakeRedis

    redis = FakeRedis()
    fast_locker = ConversationLocker(redis, ttl_seconds=5, wait_ms=10, max_wait_ms=30)
    conv_id = uuid.uuid4()

    async def hold_for(seconds: float) -> None:
        async with fast_locker.lock(conv_id):
            await asyncio.sleep(seconds)

    holder = asyncio.create_task(hold_for(0.2))
    await asyncio.sleep(0.02)
    with pytest.raises(ConversationLockError):
        async with fast_locker.lock(conv_id):
            pass  # pragma: no cover — should time out first
    await holder
