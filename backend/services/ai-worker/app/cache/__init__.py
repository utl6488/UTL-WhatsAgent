"""Semantic response cache (Phase 10).

`SemanticCache` is the runtime object the pipeline calls into. It orchestrates:

* Redis for the exact-match fast path (single GET on `sem:{co}:{pv}:{sha}`).
* Qdrant for near-match semantic search on unhit queries.
* Postgres (`semantic_cache` table) as the durable mirror we scan for invalidation
  when a prompt is republished or the KB is edited.
"""

from app.cache.semantic import CacheHit, SemanticCache, semantic_cache_collection_name

__all__ = ["CacheHit", "SemanticCache", "semantic_cache_collection_name"]
