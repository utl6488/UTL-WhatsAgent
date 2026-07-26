"""Retrieval helpers shared between the api (search) and ai-worker (ingest)."""

from utl_shared.rag.embedding import EmbeddingClient, EmbeddingResult, FakeEmbeddingClient
from utl_shared.rag.qdrant import (
    FakeQdrantClient,
    QdrantClientProtocol,
    QdrantWrapper,
    RetrievedChunk,
    tenant_collection_name,
)

__all__ = [
    "EmbeddingClient",
    "EmbeddingResult",
    "FakeEmbeddingClient",
    "FakeQdrantClient",
    "QdrantClientProtocol",
    "QdrantWrapper",
    "RetrievedChunk",
    "tenant_collection_name",
]
