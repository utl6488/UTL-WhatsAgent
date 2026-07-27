"""Presence store — thin abstraction over the ai-worker's `AgentPresence`.

The API doesn't need the assigner side; it just needs to record heartbeats and let
the SSE/WS handlers ping periodically. In dev/tests the InMemoryPresenceStore is a
plain dict; production wires the same Redis client the worker uses.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Protocol

DEFAULT_STALE_AFTER_SECONDS = 90


class PresenceStore(Protocol):
    async def heartbeat(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None: ...

    async def disconnect(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None: ...

    async def active(self, company_id: uuid.UUID) -> list[uuid.UUID]: ...


class InMemoryPresenceStore:
    def __init__(self, *, stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS) -> None:
        self._store: dict[uuid.UUID, dict[uuid.UUID, float]] = {}
        self._stale = stale_after_seconds

    async def heartbeat(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None:
        self._store.setdefault(company_id, {})[agent_id] = time.time()

    async def disconnect(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None:
        self._store.get(company_id, {}).pop(agent_id, None)

    async def active(self, company_id: uuid.UUID) -> list[uuid.UUID]:
        cutoff = time.time() - self._stale
        return [aid for aid, ts in self._store.get(company_id, {}).items() if ts >= cutoff]


class RedisPresenceStore:
    """Redis-backed store; shares the sorted-set schema with the worker."""

    def __init__(
        self, redis: Any, *, stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS
    ) -> None:
        self._redis = redis
        self._stale = stale_after_seconds

    def _key(self, company_id: uuid.UUID) -> str:
        return f"presence:agents:{company_id}"

    async def heartbeat(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None:
        key = self._key(company_id)
        await self._redis.zadd(key, {str(agent_id): time.time()})
        await self._redis.expire(key, self._stale * 4)

    async def disconnect(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None:
        await self._redis.zrem(self._key(company_id), str(agent_id))

    async def active(self, company_id: uuid.UUID) -> list[uuid.UUID]:
        cutoff = time.time() - self._stale
        raw = await self._redis.zrangebyscore(self._key(company_id), cutoff, float("inf"))
        out: list[uuid.UUID] = []
        for item in raw or []:
            value = item.decode("utf-8") if isinstance(item, bytes) else str(item)
            try:
                out.append(uuid.UUID(value))
            except ValueError:
                continue
        return out


__all__ = ["InMemoryPresenceStore", "PresenceStore", "RedisPresenceStore"]
