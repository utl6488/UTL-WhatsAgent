"""Qdrant wrapper: per-tenant collections + upsert + search.

Design (PLAN §4.5, §7.4): every tenant gets its own collection so cross-tenant leakage
is structurally impossible. We enforce that via `tenant_collection_name(company_id)`
and a `require_tenant_collection` helper that both the ingest + search paths use.

The real production dependency (`qdrant-client`) is lazily imported so unit tests can
substitute an in-process fake via the `QdrantClientProtocol` shape.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol


def tenant_collection_name(company_id: uuid.UUID) -> str:
    """Deterministic collection name for a tenant."""

    return f"kb_{company_id.hex}"


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    point_id: str
    score: float
    payload: dict[str, Any]


class QdrantClientProtocol(Protocol):
    """The subset of `qdrant_client.AsyncQdrantClient` we depend on."""

    async def get_collections(self) -> Any: ...

    async def create_collection(self, collection_name: str, vectors_config: Any) -> Any: ...

    async def upsert(self, collection_name: str, points: list[Any]) -> Any: ...

    async def search(
        self,
        collection_name: str,
        query_vector: list[float],
        limit: int,
        query_filter: Any | None = None,
        with_payload: bool = True,
    ) -> Any: ...

    async def delete(self, collection_name: str, points_selector: Any) -> Any: ...


class QdrantWrapper:
    """Domain wrapper — every call is per-tenant scoped."""

    def __init__(self, client: QdrantClientProtocol, *, vector_size: int) -> None:
        self._client = client
        self._vector_size = vector_size
        self._ensured: set[str] = set()

    async def ensure_collection(self, company_id: uuid.UUID) -> str:
        name = tenant_collection_name(company_id)
        if name in self._ensured:
            return name

        from qdrant_client import models

        existing = await self._client.get_collections()
        existing_names: set[str]
        if hasattr(existing, "collections"):
            existing_names = {c.name for c in existing.collections}
        elif isinstance(existing, list):
            existing_names = set(existing)
        else:
            existing_names = set()

        if name not in existing_names:
            await self._client.create_collection(
                collection_name=name,
                vectors_config=models.VectorParams(
                    size=self._vector_size, distance=models.Distance.COSINE
                ),
            )
        self._ensured.add(name)
        return name

    async def upsert_chunk(
        self,
        company_id: uuid.UUID,
        *,
        point_id: str,
        vector: list[float],
        payload: dict[str, Any],
    ) -> None:
        collection = await self.ensure_collection(company_id)
        from qdrant_client import models

        await self._client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=point_id, vector=vector, payload=payload),
            ],
        )

    async def search(
        self,
        company_id: uuid.UUID,
        *,
        vector: list[float],
        limit: int = 10,
    ) -> list[RetrievedChunk]:
        collection = await self.ensure_collection(company_id)
        results = await self._client.search(
            collection_name=collection,
            query_vector=vector,
            limit=limit,
            with_payload=True,
        )
        out: list[RetrievedChunk] = []
        for r in results or []:
            payload = getattr(r, "payload", None) or {}
            out.append(
                RetrievedChunk(
                    point_id=str(getattr(r, "id", "")),
                    score=float(getattr(r, "score", 0.0)),
                    payload=payload,
                )
            )
        return out

    async def delete_document(self, company_id: uuid.UUID, point_ids: list[str]) -> None:
        if not point_ids:
            return
        collection = await self.ensure_collection(company_id)
        from qdrant_client import models

        await self._client.delete(
            collection_name=collection,
            points_selector=models.PointIdsList(points=point_ids),
        )


class FakeQdrantClient:
    """In-process Qdrant substitute used by tests + local dev fallback.

    Points live in a `{collection: {point_id: (vector, payload)}}` dict. Search does
    plain cosine over the collection — good enough to prove ordering + isolation, and
    keeps the API test suite Docker-free.
    """

    def __init__(self) -> None:
        self._collections: dict[str, dict[str, tuple[list[float], dict[str, Any]]]] = {}

    async def get_collections(self) -> Any:
        # Match the shape of the real client: object with a `.collections` list.
        class _Wrap:
            def __init__(self, names: list[str]) -> None:
                self.collections = [type("C", (), {"name": name})() for name in names]

        return _Wrap(list(self._collections.keys()))

    async def create_collection(self, collection_name: str, vectors_config: Any) -> Any:
        self._collections.setdefault(collection_name, {})

    async def upsert(self, collection_name: str, points: list[Any]) -> Any:
        bucket = self._collections.setdefault(collection_name, {})
        for point in points:
            point_id = str(point.id)
            vector = list(point.vector)
            payload = point.payload or {}
            bucket[point_id] = (vector, payload)

    async def search(
        self,
        collection_name: str,
        query_vector: list[float],
        limit: int,
        query_filter: Any | None = None,
        with_payload: bool = True,
    ) -> Any:
        bucket = self._collections.get(collection_name, {})
        scored = []
        for point_id, (vector, payload) in bucket.items():
            score = _cosine(query_vector, vector)
            scored.append((score, point_id, payload))
        scored.sort(key=lambda t: t[0], reverse=True)

        results = []
        for score, point_id, payload in scored[:limit]:
            hit = type(
                "Hit",
                (),
                {"id": point_id, "score": score, "payload": payload if with_payload else None},
            )()
            results.append(hit)
        return results

    async def delete(self, collection_name: str, points_selector: Any) -> Any:
        bucket = self._collections.get(collection_name, {})
        ids = getattr(points_selector, "points", None) or []
        for point_id in ids:
            bucket.pop(str(point_id), None)


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    from math import sqrt

    na = sqrt(sum(x * x for x in a))
    nb = sqrt(sum(x * x for x in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


__all__ = [
    "FakeQdrantClient",
    "QdrantClientProtocol",
    "QdrantWrapper",
    "RetrievedChunk",
    "tenant_collection_name",
]
