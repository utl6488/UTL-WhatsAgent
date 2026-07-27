"""API-side semantic cache invalidator.

The api service doesn't call the LLM, but it *does* own the mutations (prompt
publish, KB delete) that must invalidate cache entries the ai-worker seeded. To
avoid pulling the worker's dependency graph into the api, we implement a small
PG+Redis invalidator here that mirrors `app.cache.semantic.SemanticCache.invalidate_*`.

Qdrant point cleanup is best-effort: if a Qdrant wrapper is injected we drop the
matching points, otherwise we skip and let the worker's next lookup miss + re-embed
(the Postgres row is gone at that point so it's a genuine miss, not a stale hit).
"""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import SemanticCacheEntry
from utl_shared.observability import get_logger

_log = get_logger(__name__)


class InvalidatorRedis(Protocol):
    async def delete(self, *keys: str) -> int: ...


class InvalidatorQdrant(Protocol):
    async def delete_document(self, company_id: uuid.UUID, point_ids: list[str]) -> None: ...


def _redis_key(entry: SemanticCacheEntry) -> str:
    return f"sem:{entry.company_id}:{entry.prompt_id}:{entry.prompt_version}:{entry.query_hash}"


class SemanticCacheInvalidator:
    def __init__(
        self,
        *,
        redis: InvalidatorRedis | None = None,
        qdrant: InvalidatorQdrant | None = None,
    ) -> None:
        self._redis = redis
        self._qdrant = qdrant

    async def invalidate_prompt(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        prompt_id: uuid.UUID,
        keep_version: int | None = None,
        prompt_family: list[uuid.UUID] | None = None,
    ) -> int:
        """Drop cache entries scoped to a prompt, optionally spanning the whole family.

        `prompt_family` is the set of Prompt row ids that share the same `(company, name)`
        — each version is its own Prompt row, so publishing v2 must also evict caches
        scoped to v1's Prompt id. `keep_version` preserves entries matching that version
        under the `prompt_id` argument (typically the freshly-published row).
        """

        scope_ids = list({prompt_id, *(prompt_family or [])})
        rows = list(
            (
                await session.scalars(
                    select(SemanticCacheEntry).where(
                        SemanticCacheEntry.company_id == company_id,
                        SemanticCacheEntry.prompt_id.in_(scope_ids),
                    )
                )
            ).all()
        )
        if keep_version is not None:
            rows = [
                r
                for r in rows
                if not (r.prompt_id == prompt_id and r.prompt_version == keep_version)
            ]
        if not rows:
            return 0
        await self._drop(session, company_id, rows)
        return len(rows)

    async def invalidate_company(self, session: AsyncSession, *, company_id: uuid.UUID) -> int:
        rows = list(
            (
                await session.scalars(
                    select(SemanticCacheEntry).where(SemanticCacheEntry.company_id == company_id)
                )
            ).all()
        )
        if not rows:
            return 0
        await self._drop(session, company_id, rows)
        return len(rows)

    async def _drop(
        self,
        session: AsyncSession,
        company_id: uuid.UUID,
        rows: list[SemanticCacheEntry],
    ) -> None:
        ids = [r.id for r in rows]
        redis_keys = [_redis_key(r) for r in rows]
        point_ids = [r.qdrant_point_id for r in rows if r.qdrant_point_id]

        await session.execute(delete(SemanticCacheEntry).where(SemanticCacheEntry.id.in_(ids)))
        if self._qdrant is not None and point_ids:
            try:
                await self._qdrant.delete_document(company_id, point_ids)
            except Exception as exc:
                _log.warning("semcache.qdrant_delete_failed", err=str(exc)[:200])
        if self._redis is not None and redis_keys:
            try:
                await self._redis.delete(*redis_keys)
            except Exception as exc:
                _log.warning("semcache.redis_delete_failed", err=str(exc)[:200])


# Extra type-checker sanity: Any is imported for consistent Protocol shape.
_ = Any


__all__ = [
    "InvalidatorQdrant",
    "InvalidatorRedis",
    "SemanticCacheInvalidator",
]
