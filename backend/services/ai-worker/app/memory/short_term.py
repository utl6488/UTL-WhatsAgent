"""Short-term memory: recent-turns window backed by Redis.

Redis list `mem:conv:{conversation_id}` holds the last `max_turns` messages as JSON
blobs. A new turn is `LPUSH`ed then trimmed with `LTRIM 0 max_turns-1`. Cold start:
the pipeline may hydrate from Postgres (last N `messages` rows) if the list is
empty; that's opt-in via `hydrate_if_empty`.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import orjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Message
from utl_shared.observability import get_logger

_log = get_logger(__name__)

DEFAULT_MAX_TURNS = 12
DEFAULT_TTL_SECONDS = 24 * 60 * 60


@dataclass(frozen=True, slots=True)
class TurnRecord:
    role: str  # 'user' | 'assistant' | 'agent'
    text: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_json(self) -> str:
        return orjson.dumps(
            {"role": self.role, "text": self.text, "created_at": self.created_at.isoformat()}
        ).decode("utf-8")

    @staticmethod
    def from_json(raw: str | bytes) -> TurnRecord:
        data = orjson.loads(raw)
        return TurnRecord(
            role=str(data["role"]),
            text=str(data["text"]),
            created_at=datetime.fromisoformat(str(data["created_at"])),
        )


class MemoryRedis(Protocol):
    async def lpush(self, key: str, *values: str) -> int: ...

    async def ltrim(self, key: str, start: int, end: int) -> Any: ...

    async def lrange(self, key: str, start: int, end: int) -> list[str] | list[bytes]: ...

    async def expire(self, key: str, seconds: int) -> Any: ...

    async def delete(self, *keys: str) -> int: ...


class ShortTermMemory:
    def __init__(
        self,
        redis: MemoryRedis,
        *,
        max_turns: int = DEFAULT_MAX_TURNS,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._redis = redis
        self._max_turns = max_turns
        self._ttl = ttl_seconds

    def _key(self, conversation_id: uuid.UUID) -> str:
        return f"mem:conv:{conversation_id}"

    async def append(self, conversation_id: uuid.UUID, record: TurnRecord) -> None:
        key = self._key(conversation_id)
        await self._redis.lpush(key, record.to_json())
        await self._redis.ltrim(key, 0, self._max_turns - 1)
        await self._redis.expire(key, self._ttl)

    async def recent(
        self,
        conversation_id: uuid.UUID,
        *,
        session: AsyncSession | None = None,
        hydrate_if_empty: bool = False,
    ) -> list[TurnRecord]:
        key = self._key(conversation_id)
        raw = await self._redis.lrange(key, 0, self._max_turns - 1)
        if raw:
            # `lrange` returns newest-first (because we LPUSH); flip to chronological.
            out = [TurnRecord.from_json(item) for item in raw]
            out.reverse()
            return out

        if not hydrate_if_empty or session is None:
            return []

        try:
            rows = (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(self._max_turns)
                    .execution_options(skip_tenant_filter=True)
                )
            ).all()
        except Exception as exc:
            _log.warning("memory.hydrate_failed", err=str(exc)[:200])
            return []

        rows = list(rows)
        rows.reverse()
        hydrated = [
            TurnRecord(
                role=_role_for(row),
                text=(row.text or "").strip(),
                created_at=row.created_at,
            )
            for row in rows
            if (row.text or "").strip()
        ]
        # Note: we deliberately do NOT re-prime Redis here. `publish_outbound` is the
        # single writer that appends every turn as it occurs, so re-priming would
        # duplicate the current-turn inbound row (persist_inbound put it in PG before
        # this hydration ran). Cold-worker reads pay a small SELECT until the first
        # outbound turn appends to Redis; that's a fair trade for consistency.
        return hydrated

    async def clear(self, conversation_id: uuid.UUID) -> None:
        await self._redis.delete(self._key(conversation_id))


def _role_for(message: Message) -> str:
    direction = getattr(message.direction, "value", str(message.direction))
    if direction == "inbound":
        return "user"
    sender = getattr(message.sender_type, "value", str(message.sender_type))
    if sender == "agent":
        return "agent"
    return "assistant"


__all__ = ["MemoryRedis", "ShortTermMemory", "TurnRecord"]
