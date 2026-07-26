"""KB ingest pipeline: happy path, empty text failure, isolation."""

from __future__ import annotations

import uuid
from typing import Any

import orjson
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.consumers.kb_consumer import KbIngestConsumer
from app.kb.pipeline import KbIngestError, ingest_document
from utl_shared.models import BillingPlan, Company, KbChunk, KbDocument
from utl_shared.models.enums import CompanyStatus, KbDocumentStatus, KbSourceType
from utl_shared.rag import FakeEmbeddingClient, FakeQdrantClient, QdrantWrapper


class InMemoryFetcher:
    def __init__(self) -> None:
        self._store: dict[str, bytes] = {}

    def put(self, key: str, body: bytes) -> None:
        self._store[key] = body

    async def get(self, key: str) -> bytes:
        return self._store[key]


@pytest.fixture
async def seed_company(session_factory: async_sessionmaker) -> uuid.UUID:
    async with session_factory() as session:
        plan = BillingPlan(code="free-p7", name="Free-P7", price_usd_month=0)
        company = Company(slug="kb-tenant", name="KB Tenant", status=CompanyStatus.ACTIVE)
        session.add_all([plan, company])
        await session.commit()
        return company.id


@pytest.fixture
def embedder() -> FakeEmbeddingClient:
    return FakeEmbeddingClient(dim=64)


@pytest.fixture
def qdrant(embedder: FakeEmbeddingClient) -> QdrantWrapper:
    return QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)


async def _create_document(
    session_factory: async_sessionmaker,
    company_id: uuid.UUID,
    body: bytes,
) -> uuid.UUID:
    async with session_factory() as session:
        doc = KbDocument(
            company_id=company_id,
            title="doc",
            source_type=KbSourceType.UPLOAD,
            content_sha256=uuid.uuid4().hex,
            mime_type="text/plain",
            size_bytes=len(body),
            status=KbDocumentStatus.UPLOADED,
            object_key="kb/test/doc.txt",
        )
        session.add(doc)
        await session.commit()
        return doc.id


async def test_pipeline_flips_document_to_ready(
    session_factory: async_sessionmaker,
    seed_company: uuid.UUID,
    embedder: FakeEmbeddingClient,
    qdrant: QdrantWrapper,
) -> None:
    text = " ".join(f"word{i}" for i in range(300))
    doc_id = await _create_document(session_factory, seed_company, text.encode("utf-8"))

    async with session_factory() as session:
        doc = (
            await session.scalars(select(KbDocument).where(KbDocument.id == doc_id))
        ).one()
        chunk_count = await ingest_document(
            doc,
            text.encode("utf-8"),
            session=session,
            embedder=embedder,
            qdrant=qdrant,
            target_tokens=50,
            overlap_tokens=10,
        )
        await session.commit()
    assert chunk_count >= 3

    async with session_factory() as session:
        doc = (
            await session.scalars(select(KbDocument).where(KbDocument.id == doc_id))
        ).one()
        chunks = (
            await session.scalars(select(KbChunk).where(KbChunk.document_id == doc_id))
        ).all()
    assert doc.status is KbDocumentStatus.READY
    assert doc.ready_at is not None
    assert len(chunks) == chunk_count


async def test_pipeline_empty_text_marks_failed(
    session_factory: async_sessionmaker,
    seed_company: uuid.UUID,
    embedder: FakeEmbeddingClient,
    qdrant: QdrantWrapper,
) -> None:
    doc_id = await _create_document(session_factory, seed_company, b"")

    async with session_factory() as session:
        doc = (
            await session.scalars(select(KbDocument).where(KbDocument.id == doc_id))
        ).one()
        with pytest.raises(KbIngestError):
            await ingest_document(
                doc,
                b"",
                session=session,
                embedder=embedder,
                qdrant=qdrant,
                target_tokens=100,
                overlap_tokens=0,
            )
        await session.commit()

    async with session_factory() as session:
        doc = (
            await session.scalars(select(KbDocument).where(KbDocument.id == doc_id))
        ).one()
    assert doc.status is KbDocumentStatus.FAILED
    assert doc.error is not None


async def test_kb_consumer_end_to_end(
    session_factory: async_sessionmaker,
    seed_company: uuid.UUID,
    embedder: FakeEmbeddingClient,
    qdrant: QdrantWrapper,
) -> None:
    """The exit-criterion path: JSON job → text pulled from object store → ready."""

    body = "Our support hours are 9am to 5pm on weekdays.".encode("utf-8")
    doc_id = await _create_document(session_factory, seed_company, body)

    fetcher = InMemoryFetcher()
    fetcher.put("kb/test/doc.txt", body)

    consumer = KbIngestConsumer(
        session_factory=session_factory,
        object_fetcher=fetcher,
        embedder=embedder,
        qdrant=qdrant,
        target_tokens=100,
        overlap_tokens=10,
    )

    job = orjson.dumps(
        {
            "company_id": str(seed_company),
            "document_id": str(doc_id),
            "object_key": "kb/test/doc.txt",
            "source_type": "upload",
            "mime_type": "text/plain",
        }
    )
    ok = await consumer.handle(job, "corr-kb")
    assert ok is True

    async with session_factory() as session:
        doc = (
            await session.scalars(select(KbDocument).where(KbDocument.id == doc_id))
        ).one()
    assert doc.status is KbDocumentStatus.READY

    # And Qdrant search on that tenant returns our chunk.
    query = await embedder.embed("Our support hours are 9am to 5pm on weekdays.")
    hits = await qdrant.search(seed_company, vector=query.vector, limit=5)
    assert hits
    assert hits[0].payload["document_id"] == str(doc_id)


async def test_kb_consumer_isolates_tenants(
    session_factory: async_sessionmaker,
    seed_company: uuid.UUID,
    embedder: FakeEmbeddingClient,
    qdrant: QdrantWrapper,
) -> None:
    """Two tenants' chunks land in disjoint Qdrant collections and disjoint DB scopes."""

    # Tenant A doc.
    body_a = b"Tenant A confidential support playbook."
    doc_a_id = await _create_document(session_factory, seed_company, body_a)

    # Tenant B doc.
    async with session_factory() as session:
        other = Company(slug="kb-other", name="Other", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.commit()
        tenant_b = other.id
    body_b = b"Tenant B confidential support playbook."
    doc_b_id = await _create_document(session_factory, tenant_b, body_b)

    fetcher = InMemoryFetcher()
    fetcher.put("kb/test/doc.txt", body_a)  # both docs use the same key in this test

    consumer = KbIngestConsumer(
        session_factory=session_factory,
        object_fetcher=fetcher,
        embedder=embedder,
        qdrant=qdrant,
    )

    async def _run(doc_id: uuid.UUID, company_id: uuid.UUID, payload_body: bytes) -> None:
        fetcher.put("kb/test/doc.txt", payload_body)
        job = orjson.dumps(
            {
                "company_id": str(company_id),
                "document_id": str(doc_id),
                "object_key": "kb/test/doc.txt",
                "source_type": "upload",
                "mime_type": "text/plain",
            }
        )
        await consumer.handle(job, "c")

    await _run(doc_a_id, seed_company, body_a)
    await _run(doc_b_id, tenant_b, body_b)

    # A queries their tenant scope → sees only A's document.
    query_a = await embedder.embed("Tenant A confidential support playbook.")
    hits_a = await qdrant.search(seed_company, vector=query_a.vector, limit=10)
    assert hits_a
    for h in hits_a:
        assert h.payload["document_id"] == str(doc_a_id)

    # B queries their tenant scope → sees only B's document.
    hits_b = await qdrant.search(tenant_b, vector=query_a.vector, limit=10)
    assert hits_b
    for h in hits_b:
        assert h.payload["document_id"] == str(doc_b_id)
