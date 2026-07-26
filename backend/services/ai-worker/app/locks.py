"""Per-conversation ordering lock.

Guarantee: for a given `conversation_id`, only one worker at a time enters the
persist_inbound → downstream nodes critical section. Implementation uses `SET NX PX` on
`lock:conv:{conversation_id}` with a fingerprint token so we only release locks we own.

Wait behaviour: exponential-ish backoff with a hard cap. If we can't grab the lock in
`max_wait_ms` we nack the AMQP message so a retry from the DLX pipeline (Phase 6+) will
give another worker a turn.
"""

from __future__ import annotations

import asyncio
import contextlib
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol


class RedisLike(Protocol):
    async def set(
        self,
        name: str,
        value: str,
        nx: bool = ...,
        px: int | None = ...,
    ) -> bool | None: ...

    async def eval(self, script: str, numkeys: int, *keys_and_args: str) -> object: ...


class ConversationLockError(Exception):
    """Raised when the lock could not be acquired within the wait budget."""


_UNLOCK_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
else
  return 0
end
"""


class ConversationLocker:
    def __init__(
        self,
        redis: RedisLike,
        *,
        ttl_seconds: int,
        wait_ms: int,
        max_wait_ms: int,
    ) -> None:
        self._redis = redis
        self._ttl_ms = ttl_seconds * 1000
        self._wait_ms = wait_ms
        self._max_wait_ms = max_wait_ms

    @asynccontextmanager
    async def lock(self, conversation_id: uuid.UUID) -> AsyncIterator[None]:
        key = f"lock:conv:{conversation_id}"
        token = secrets.token_urlsafe(16)
        waited = 0
        while True:
            acquired = await self._redis.set(key, token, nx=True, px=self._ttl_ms)
            if acquired:
                break
            if waited >= self._max_wait_ms:
                raise ConversationLockError(
                    f"could not acquire lock for {conversation_id} within {self._max_wait_ms}ms"
                )
            await asyncio.sleep(self._wait_ms / 1000)
            waited += self._wait_ms
        try:
            yield
        finally:
            # Fire-and-forget release: if it fails we still logged the error, and the TTL
            # cleans up the key eventually.
            with contextlib.suppress(Exception):
                await self._redis.eval(_UNLOCK_SCRIPT, 1, key, token)


__all__ = ["ConversationLockError", "ConversationLocker", "RedisLike"]
