"""Semantic response cache — exact + near-match with PG mirror.

Lookup order for a `(company_id, prompt_id, prompt_version, query_text)` tuple:

1. **Redis exact match.** Key `sem:{company_id}:{prompt_id}:{prompt_version}:{sha256}`
   holds a JSON blob with the cached reply metadata. Hit → return in a single call.
2. **Qdrant near match.** Miss → embed the query, search the tenant's semcache
   collection (`semcache_{company_id}`) filtered by `(prompt_id, prompt_version)`.
   Hit above `min_score` (default 0.92) → return + hydrate Redis with the exact
   key so subsequent identical asks skip Qdrant.
3. **Postgres write on miss + successful LLM call.** `write()` (called after
   `llm_call`) upserts the mirror row, stores the vector in Qdrant, primes Redis.

Invalidation:
* `invalidate_prompt(prompt_id)` — called by the prompt registry when a new version
  is published. Deletes every mirror row bound to older versions of that prompt,
  drops the matching Qdrant points, and best-effort deletes the Redis keys.
* `invalidate_company(company_id)` — called by KB mutations. Same treatment but
  scoped to the whole tenant.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

import orjson
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import SemanticCacheEntry
from utl_shared.observability import get_logger
from utl_shared.rag import EmbeddingClient

_log = get_logger(__name__)


DEFAULT_TTL_SECONDS = 7 * 24 * 60 * 60


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _query_hash(text: str) -> str:
    return hashlib.sha256(_normalize(text).encode("utf-8")).hexdigest()


def semantic_cache_collection_name(company_id: uuid.UUID) -> str:
    """Per-tenant Qdrant collection for semcache vectors."""

    return f"semcache_{company_id.hex}"


class CacheRedis(Protocol):
    async def get(self, key: str) -> str | bytes | None: ...

    async def set(self, key: str, value: str, ex: int | None = ...) -> Any: ...

    async def delete(self, *keys: str) -> int: ...

    # Note: scan_iter is intentionally not on the Protocol — real `redis.asyncio` widens
    # the signature and there's no need for the semcache to enumerate keys (invalidation
    # scans the PG mirror and drops keys by explicit list).


class SemcacheQdrant(Protocol):
    """The subset of QdrantWrapper the cache needs.

    We inject via a tiny protocol (rather than the full wrapper) so tests can supply a
    lightweight fake without wiring the real Qdrant client.
    """

    async def ensure_collection(self, company_id: uuid.UUID) -> str: ...

    async def upsert_chunk(
        self,
        company_id: uuid.UUID,
        *,
        point_id: str,
        vector: list[float],
        payload: dict[str, Any],
    ) -> None: ...

    async def search(
        self,
        company_id: uuid.UUID,
        *,
        vector: list[float],
        limit: int = 10,
    ) -> Any: ...

    async def delete_document(self, company_id: uuid.UUID, point_ids: list[str]) -> None: ...


@dataclass(frozen=True, slots=True)
class CacheHit:
    """Result of a successful cache lookup."""

    entry_id: uuid.UUID
    reply_text: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    query_hash: str
    matched_via: str  # 'exact' | 'semantic'
    score: float = 1.0


class SemanticCache:
    def __init__(
        self,
        *,
        redis: CacheRedis,
        qdrant: SemcacheQdrant,
        embedder: EmbeddingClient,
        min_score: float = 0.92,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._redis = redis
        self._qdrant = qdrant
        self._embedder = embedder
        self._min_score = min_score
        self._ttl = ttl_seconds

    # ---- Lookup ----------------------------------------------------------

    async def lookup(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        prompt_id: uuid.UUID,
        prompt_version: int,
        query_text: str,
    ) -> CacheHit | None:
        query_hash = _query_hash(query_text)

        # 1) Redis exact match.
        redis_key = self._redis_key(company_id, prompt_id, prompt_version, query_hash)
        cached = await self._redis.get(redis_key)
        if cached is not None:
            try:
                data = orjson.loads(cached)
                await self._bump_hit(session, uuid.UUID(str(data["entry_id"])))
                return CacheHit(
                    entry_id=uuid.UUID(str(data["entry_id"])),
                    reply_text=str(data["reply_text"]),
                    model=str(data["model"]),
                    provider=str(data["provider"]),
                    prompt_tokens=int(data.get("prompt_tokens", 0)),
                    completion_tokens=int(data.get("completion_tokens", 0)),
                    query_hash=query_hash,
                    matched_via="exact",
                    score=1.0,
                )
            except (orjson.JSONDecodeError, ValueError, KeyError) as exc:
                _log.warning("semcache.corrupt_redis_value", key=redis_key, err=str(exc))
                await self._redis.delete(redis_key)

        # 2) Postgres exact match (Redis warm-up on cold node).
        pg_hit = await self._pg_lookup_exact(
            session, company_id, prompt_id, prompt_version, query_hash
        )
        if pg_hit is not None:
            await self._prime_redis(pg_hit)
            await self._bump_hit(session, pg_hit.id)
            return CacheHit(
                entry_id=pg_hit.id,
                reply_text=pg_hit.reply_text,
                model=pg_hit.reply_model,
                provider=pg_hit.reply_provider,
                prompt_tokens=pg_hit.prompt_tokens,
                completion_tokens=pg_hit.completion_tokens,
                query_hash=query_hash,
                matched_via="exact",
                score=1.0,
            )

        # 3) Qdrant semantic near-match.
        embedding = await self._embedder.embed(query_text)
        results = await self._qdrant.search(company_id, vector=embedding.vector, limit=5)
        for hit in results or []:
            payload = getattr(hit, "payload", None) or {}
            if str(payload.get("prompt_id")) != str(prompt_id):
                continue
            if int(payload.get("prompt_version", -1)) != prompt_version:
                continue
            score = float(getattr(hit, "score", 0.0))
            if score < self._min_score:
                continue
            entry_id_raw = payload.get("entry_id")
            if entry_id_raw is None:
                continue
            try:
                entry_id = uuid.UUID(str(entry_id_raw))
            except ValueError:
                continue
            row = await session.get(SemanticCacheEntry, entry_id)
            if row is None:
                continue
            await self._prime_redis(row)
            await self._bump_hit(session, row.id)
            return CacheHit(
                entry_id=row.id,
                reply_text=row.reply_text,
                model=row.reply_model,
                provider=row.reply_provider,
                prompt_tokens=row.prompt_tokens,
                completion_tokens=row.completion_tokens,
                query_hash=query_hash,
                matched_via="semantic",
                score=score,
            )

        return None

    # ---- Write ----------------------------------------------------------

    async def write(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        prompt_id: uuid.UUID,
        prompt_version: int,
        query_text: str,
        reply_text: str,
        model: str,
        provider: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost_usd: Decimal | float = 0,
    ) -> SemanticCacheEntry:
        query_hash = _query_hash(query_text)

        existing = await self._pg_lookup_exact(
            session, company_id, prompt_id, prompt_version, query_hash
        )
        if existing is not None:
            # Fresher reply wins — update in place, keep hit counters.
            existing.reply_text = reply_text
            existing.reply_model = model
            existing.reply_provider = provider
            existing.prompt_tokens = prompt_tokens
            existing.completion_tokens = completion_tokens
            existing.cost_usd = float(Decimal(cost_usd))
            await session.flush()
            entry = existing
        else:
            entry = SemanticCacheEntry(
                company_id=company_id,
                prompt_id=prompt_id,
                prompt_version=prompt_version,
                query_hash=query_hash,
                query_text=query_text,
                reply_text=reply_text,
                reply_model=model,
                reply_provider=provider,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=float(Decimal(cost_usd)),
            )
            session.add(entry)
            await session.flush()

        # Embed + upsert to Qdrant so future near-matches find us.
        try:
            embedding = await self._embedder.embed(query_text)
            point_id = entry.qdrant_point_id or uuid.uuid4().hex
            await self._qdrant.upsert_chunk(
                company_id,
                point_id=point_id,
                vector=embedding.vector,
                payload={
                    "entry_id": str(entry.id),
                    "prompt_id": str(prompt_id),
                    "prompt_version": prompt_version,
                    "query_text": query_text,
                },
            )
            if entry.qdrant_point_id != point_id:
                entry.qdrant_point_id = point_id
                await session.flush()
        except Exception as exc:
            _log.warning("semcache.qdrant_write_failed", err=str(exc)[:200])

        await self._prime_redis(entry)
        return entry

    # ---- Invalidation ---------------------------------------------------

    async def invalidate_prompt(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        prompt_id: uuid.UUID,
        keep_version: int | None = None,
    ) -> int:
        """Drop cache for a prompt, optionally keeping the newly-published version."""

        stmt = select(SemanticCacheEntry).where(
            SemanticCacheEntry.company_id == company_id,
            SemanticCacheEntry.prompt_id == prompt_id,
        )
        if keep_version is not None:
            stmt = stmt.where(SemanticCacheEntry.prompt_version != keep_version)
        stmt = stmt.execution_options(skip_tenant_filter=True)

        rows = list((await session.scalars(stmt)).all())
        if not rows:
            return 0

        point_ids = [r.qdrant_point_id for r in rows if r.qdrant_point_id]
        redis_keys = [
            self._redis_key(r.company_id, r.prompt_id, r.prompt_version, r.query_hash) for r in rows
        ]

        del_stmt = delete(SemanticCacheEntry).where(SemanticCacheEntry.id.in_([r.id for r in rows]))
        await session.execute(del_stmt.execution_options(skip_tenant_filter=True))

        if point_ids:
            try:
                await self._qdrant.delete_document(company_id, point_ids)
            except Exception as exc:
                _log.warning("semcache.qdrant_delete_failed", err=str(exc)[:200])
        if redis_keys:
            try:
                await self._redis.delete(*redis_keys)
            except Exception as exc:
                _log.warning("semcache.redis_delete_failed", err=str(exc)[:200])

        return len(rows)

    async def invalidate_company(self, session: AsyncSession, *, company_id: uuid.UUID) -> int:
        stmt = (
            select(SemanticCacheEntry)
            .where(SemanticCacheEntry.company_id == company_id)
            .execution_options(skip_tenant_filter=True)
        )
        rows = list((await session.scalars(stmt)).all())
        if not rows:
            return 0

        point_ids = [r.qdrant_point_id for r in rows if r.qdrant_point_id]
        redis_keys = [
            self._redis_key(r.company_id, r.prompt_id, r.prompt_version, r.query_hash) for r in rows
        ]
        await session.execute(
            delete(SemanticCacheEntry)
            .where(SemanticCacheEntry.company_id == company_id)
            .execution_options(skip_tenant_filter=True)
        )
        if point_ids:
            try:
                await self._qdrant.delete_document(company_id, point_ids)
            except Exception as exc:
                _log.warning("semcache.qdrant_delete_failed", err=str(exc)[:200])
        if redis_keys:
            try:
                await self._redis.delete(*redis_keys)
            except Exception as exc:
                _log.warning("semcache.redis_delete_failed", err=str(exc)[:200])
        return len(rows)

    # ---- Helpers --------------------------------------------------------

    def _redis_key(
        self, company_id: uuid.UUID, prompt_id: uuid.UUID, version: int, query_hash: str
    ) -> str:
        return f"sem:{company_id}:{prompt_id}:{version}:{query_hash}"

    async def _prime_redis(self, entry: SemanticCacheEntry) -> None:
        payload = orjson.dumps(
            {
                "entry_id": str(entry.id),
                "reply_text": entry.reply_text,
                "model": entry.reply_model,
                "provider": entry.reply_provider,
                "prompt_tokens": entry.prompt_tokens,
                "completion_tokens": entry.completion_tokens,
            }
        ).decode("utf-8")
        key = self._redis_key(
            entry.company_id, entry.prompt_id, entry.prompt_version, entry.query_hash
        )
        try:
            await self._redis.set(key, payload, ex=self._ttl)
        except Exception as exc:
            _log.warning("semcache.redis_set_failed", err=str(exc)[:200])

    async def _pg_lookup_exact(
        self,
        session: AsyncSession,
        company_id: uuid.UUID,
        prompt_id: uuid.UUID,
        prompt_version: int,
        query_hash: str,
    ) -> SemanticCacheEntry | None:
        stmt = (
            select(SemanticCacheEntry)
            .where(
                SemanticCacheEntry.company_id == company_id,
                SemanticCacheEntry.prompt_id == prompt_id,
                SemanticCacheEntry.prompt_version == prompt_version,
                SemanticCacheEntry.query_hash == query_hash,
            )
            .execution_options(skip_tenant_filter=True)
        )
        return (await session.scalars(stmt)).one_or_none()

    async def _bump_hit(self, session: AsyncSession, entry_id: uuid.UUID) -> None:
        await session.execute(
            update(SemanticCacheEntry)
            .where(SemanticCacheEntry.id == entry_id)
            .values(hits=SemanticCacheEntry.hits + 1, last_hit_at=datetime.now(UTC))
            .execution_options(skip_tenant_filter=True)
        )


__all__ = [
    "CacheHit",
    "CacheRedis",
    "SemanticCache",
    "SemcacheQdrant",
    "semantic_cache_collection_name",
]
