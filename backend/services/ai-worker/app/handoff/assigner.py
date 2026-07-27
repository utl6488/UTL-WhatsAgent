"""Round-robin agent assignment.

For each tenant we maintain a Redis sorted set `handoff:last_assigned:{company_id}`
where the score is the Unix timestamp when the agent last picked up a conversation.
The assigner picks the currently-online agent with the smallest score (i.e. the one
who has been waiting longest), bumps their score, and returns their id.

Falls back to a stable ordering (sorted by uuid) when no scores exist yet.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Protocol


class NoAgentAvailableError(RuntimeError):
    """No online agents currently satisfy the round-robin pool."""


class AssignerRedis(Protocol):
    async def zadd(self, name: str, mapping: dict[str, float]) -> int: ...

    async def zscore(self, name: str, value: str) -> float | None: ...


class RoundRobinAssigner:
    def __init__(self, redis: AssignerRedis) -> None:
        self._redis = redis

    def _key(self, company_id: uuid.UUID) -> str:
        return f"handoff:last_assigned:{company_id}"

    async def assign(
        self,
        company_id: uuid.UUID,
        candidate_agent_ids: list[uuid.UUID],
        *,
        now: float | None = None,
    ) -> uuid.UUID:
        if not candidate_agent_ids:
            raise NoAgentAvailableError(f"no candidates for {company_id}")

        key = self._key(company_id)
        scores: dict[uuid.UUID, float] = {}
        for agent_id in candidate_agent_ids:
            raw = await self._redis.zscore(key, str(agent_id))
            scores[agent_id] = float(raw) if raw is not None else 0.0

        # Least-recently-assigned wins. Break ties on uuid for determinism in tests.
        chosen = min(scores.items(), key=lambda pair: (pair[1], str(pair[0])))[0]

        stamp = time.time() if now is None else now
        await self._redis.zadd(key, {str(chosen): stamp})
        return chosen


# Kept for Protocol-import parity.
_ = Any


__all__ = ["AssignerRedis", "NoAgentAvailableError", "RoundRobinAssigner"]
