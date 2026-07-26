"""utl_shared.rag: embedder + QdrantWrapper isolation."""

from __future__ import annotations

import uuid

import pytest

from utl_shared.rag import FakeEmbeddingClient, FakeQdrantClient, QdrantWrapper, tenant_collection_name


def test_tenant_collection_name_is_deterministic() -> None:
    company_a = uuid.UUID("00000000-0000-0000-0000-000000000001")
    company_b = uuid.UUID("00000000-0000-0000-0000-000000000002")
    assert tenant_collection_name(company_a) == "kb_00000000000000000000000000000001"
    assert tenant_collection_name(company_a) != tenant_collection_name(company_b)


async def test_fake_embedding_client_is_deterministic() -> None:
    client = FakeEmbeddingClient(dim=64)
    a = await client.embed("hello world")
    b = await client.embed("hello world")
    assert a.vector == b.vector
    assert len(a.vector) == 64
    assert a.model.startswith("fake/")


async def test_fake_embedding_client_differs_for_different_texts() -> None:
    client = FakeEmbeddingClient(dim=64)
    a = await client.embed("hello world")
    c = await client.embed("goodbye world")
    assert a.vector != c.vector


async def test_qdrant_wrapper_search_isolates_tenants() -> None:
    company_a = uuid.uuid4()
    company_b = uuid.uuid4()
    embedder = FakeEmbeddingClient(dim=64)
    wrapper = QdrantWrapper(FakeQdrantClient(), vector_size=64)

    doc_a = await embedder.embed("customer support hours")
    doc_b = await embedder.embed("customer support hours")

    await wrapper.upsert_chunk(
        company_a, point_id="a1", vector=doc_a.vector, payload={"text": "A: support"}
    )
    await wrapper.upsert_chunk(
        company_b, point_id="b1", vector=doc_b.vector, payload={"text": "B: support"}
    )

    query = await embedder.embed("what are the support hours")
    hits_a = await wrapper.search(company_a, vector=query.vector, limit=5)
    hits_b = await wrapper.search(company_b, vector=query.vector, limit=5)

    assert [h.point_id for h in hits_a] == ["a1"]
    assert [h.point_id for h in hits_b] == ["b1"]
    assert hits_a[0].payload["text"].startswith("A:")
    assert hits_b[0].payload["text"].startswith("B:")


async def test_qdrant_wrapper_search_returns_zero_for_empty_tenant() -> None:
    wrapper = QdrantWrapper(FakeQdrantClient(), vector_size=64)
    hits = await wrapper.search(uuid.uuid4(), vector=[0.0] * 64, limit=5)
    assert hits == []


def test_fake_embedding_client_rejects_bad_dim() -> None:
    with pytest.raises(ValueError):
        FakeEmbeddingClient(dim=0)
    with pytest.raises(ValueError):
        FakeEmbeddingClient(dim=8192)
