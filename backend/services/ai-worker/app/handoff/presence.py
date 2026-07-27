"""Agent presence tracker (Redis sorted-set backed).

Each tenant has a sorted set `presence:agents:{company_id}` where the score is the
agent's last-seen Unix timestamp. Members with a score older than `stale_after_seconds`
are treated as offline and skipped by the assigner.

The API exposes `POST /agent/presence` (heartbeat) and `DELETE /agent/presence`
(disconnect). SSE + WS handlers heartbeat every N seconds while the socket is open.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Protocol

DEFAULT_STALE_AFTER_SECONDS = 90


class PresenceRedis(Protocol):
    async def zadd(self, name: str, mapping: dict[str, float]) -> int: ...

    async def zrem(self, name: str, *values: str) -> int: ...

    async def zrangebyscore(
        self,
        name: str,
        min: float,
        max: float,
        start: int | None = ...,
        num: int | None = ...,
        withscores: bool = ...,
    ) -> list[Any]: ...

    async def zremrangebyscore(self, name: str, min: float, max: float) -> int: ...

    async def expire(self, key: str, seconds: int) -> Any: ...


class AgentPresence:
    def __init__(
        self,
        redis: PresenceRedis,
        *,
        stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS,
    ) -> None:
        self._redis = redis
        self._stale = stale_after_seconds

    def _key(self, company_id: uuid.UUID) -> str:
        return f"presence:agents:{company_id}"

    async def heartbeat(
        self, company_id: uuid.UUID, agent_id: uuid.UUID, *, now: float | None = None
    ) -> None:
        ts = time.time() if now is None else now
        key = self._key(company_id)
        await self._redis.zadd(key, {str(agent_id): ts})
        # TTL slightly longer than the stale window so idle tenants free the key.
        await self._redis.expire(key, self._stale * 4)

    async def disconnect(self, company_id: uuid.UUID, agent_id: uuid.UUID) -> None:
        await self._redis.zrem(self._key(company_id), str(agent_id))

    async def sweep_stale(self, company_id: uuid.UUID, *, now: float | None = None) -> int:
        cutoff = (time.time() if now is None else now) - self._stale
        return await self._redis.zremrangebyscore(self._key(company_id), 0, cutoff)

    async def active(self, company_id: uuid.UUID, *, now: float | None = None) -> list[uuid.UUID]:
        cutoff = (time.time() if now is None else now) - self._stale
        raw = await self._redis.zrangebyscore(self._key(company_id), cutoff, float("inf"))
        out: list[uuid.UUID] = []
        for item in raw or []:
            value = item.decode("utf-8") if isinstance(item, bytes) else str(item)
            try:
                out.append(uuid.UUID(value))
            except ValueError:
                continue
        return out


__all__ = ["AgentPresence", "PresenceRedis"]
