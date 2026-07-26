"""/kb routes + Phase-7 E2E: upload → ingest → search → isolation."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.kb.object_store import InMemoryObjectStore
from app.kb.publisher import InMemoryKbIngestPublisher, KbIngestJob
from utl_shared.models import KbChunk, KbDocument
from utl_shared.models.enums import KbDocumentStatus
from utl_shared.rag import FakeEmbeddingClient, FakeQdrantClient, QdrantWrapper


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def object_store() -> InMemoryObjectStore:
    return InMemoryObjectStore()


@pytest.fixture
def kb_publisher() -> InMemoryKbIngestPublisher:
    return InMemoryKbIngestPublisher()


@pytest.fixture
def embedder() -> FakeEmbeddingClient:
    return FakeEmbeddingClient(dim=64)


@pytest.fixture
def qdrant_wrapper(embedder: FakeEmbeddingClient) -> QdrantWrapper:
    return QdrantWrapper(FakeQdrantClient(), vector_size=embedder.dim)


@pytest.fixture(autouse=True)
def _kb_overrides(
    app: Any,
    object_store: InMemoryObjectStore,
    kb_publisher: InMemoryKbIngestPublisher,
    embedder: FakeEmbeddingClient,
    qdrant_wrapper: QdrantWrapper,
) -> None:
    from app.deps.services import (
        get_embedding_client,
        get_kb_publisher,
        get_kb_service,
        get_object_store,
        get_qdrant_wrapper,
    )
    from app.kb.service import KbIngestService

    app.dependency_overrides[get_object_store] = lambda: object_store
    app.dependency_overrides[get_kb_publisher] = lambda: kb_publisher
    app.dependency_overrides[get_kb_service] = lambda: KbIngestService(
        object_store=object_store, publisher=kb_publisher
    )
    app.dependency_overrides[get_embedding_client] = lambda: embedder
    app.dependency_overrides[get_qdrant_wrapper] = lambda: qdrant_wrapper


# ---- Upload path ---------------------------------------------------------


def test_upload_document_creates_row_and_enqueues_job(
    client: TestClient,
    seeded: dict[str, Any],
    object_store: InMemoryObjectStore,
    kb_publisher: InMemoryKbIngestPublisher,
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])

    resp = client.post(
        "/api/v1/kb/documents",
        headers=_hdr(token),
        files={"file": ("hello.txt", b"Support hours are 9am to 5pm.\n", "text/plain")},
        data={"title": "Support Policy"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["title"] == "Support Policy"
    assert body["status"] == "uploaded"
    assert len(object_store.keys()) == 1
    assert len(kb_publisher.jobs) == 1
    assert isinstance(kb_publisher.jobs[0], KbIngestJob)


def test_upload_duplicate_content_dedupes(
    client: TestClient,
    seeded: dict[str, Any],
    kb_publisher: InMemoryKbIngestPublisher,
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    first = client.post(
        "/api/v1/kb/documents",
        headers=_hdr(token),
        files={"file": ("a.txt", b"identical content", "text/plain")},
    )
    assert first.status_code == 201
    second = client.post(
        "/api/v1/kb/documents",
        headers=_hdr(token),
        files={"file": ("b.txt", b"identical content", "text/plain")},
    )
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    # Only one ingest job was published.
    assert len(kb_publisher.jobs) == 1


def test_upload_empty_body_rejected(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/kb/documents",
        headers=_hdr(token),
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "kb.upload.rejected"


def test_url_upload_rejects_ssrf(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/kb/documents/from-url",
        headers=_hdr(token),
        json={"url": "http://169.254.169.254/latest/meta-data/"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "kb.upload.ssrf_blocked"


def test_upload_denied_for_viewer(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.post(
        "/api/v1/kb/documents",
        headers=_hdr(token),
        files={"file": ("x.txt", b"nope", "text/plain")},
    )
    assert resp.status_code == 403


# ---- Search + isolation --------------------------------------------------


async def _seed_ready_document_with_chunk(
    session_factory: Any,
    company_id: uuid.UUID,
    qdrant: QdrantWrapper,
    embedder: FakeEmbeddingClient,
    *,
    text: str,
    title: str,
) -> uuid.UUID:
    """Manually seed a ready document + chunk in both Postgres and Qdrant."""

    from datetime import UTC, datetime

    from utl_shared.models.enums import KbSourceType

    embedding = await embedder.embed(text)
    point_id = uuid.uuid4().hex

    async with session_factory() as session:
        doc = KbDocument(
            company_id=company_id,
            title=title,
            source_type=KbSourceType.UPLOAD,
            content_sha256=uuid.uuid4().hex,
            mime_type="text/plain",
            size_bytes=len(text),
            status=KbDocumentStatus.READY,
            ready_at=datetime.now(UTC),
        )
        session.add(doc)
        await session.flush()

        session.add(
            KbChunk(
                company_id=company_id,
                document_id=doc.id,
                chunk_index=0,
                text=text,
                token_count=len(text.split()),
                embedding_model=embedding.model,
                qdrant_point_id=point_id,
                chunk_metadata={"chunk_index": 0},
            )
        )
        await session.commit()

    await qdrant.upsert_chunk(
        company_id,
        point_id=point_id,
        vector=embedding.vector,
        payload={
            "company_id": str(company_id),
            "document_id": str(doc.id),
            "chunk_index": 0,
            "text": text,
            "token_count": len(text.split()),
            "title": title,
        },
    )
    return doc.id


async def test_search_returns_ingested_chunk(
    client: TestClient,
    seeded: dict[str, Any],
    session_factory: Any,
    embedder: FakeEmbeddingClient,
    qdrant_wrapper: QdrantWrapper,
) -> None:
    await _seed_ready_document_with_chunk(
        session_factory,
        seeded["company_id"],
        qdrant_wrapper,
        embedder,
        text="Support hours are 9am to 5pm on weekdays.",
        title="Support Hours",
    )

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/kb/search",
        headers=_hdr(token),
        json={"query": "Support hours are 9am to 5pm on weekdays.", "limit": 3},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["payload"]["title"] == "Support Hours"


async def test_search_isolates_other_tenants(
    client: TestClient,
    seeded: dict[str, Any],
    session_factory: Any,
    embedder: FakeEmbeddingClient,
    qdrant_wrapper: QdrantWrapper,
) -> None:
    """Tenant A's document must NOT be visible to Tenant B via search."""

    from utl_shared.models import Company
    from utl_shared.models.enums import CompanyStatus

    other_company_id: uuid.UUID
    async with session_factory() as session:
        other = Company(slug="other", name="Other Co", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.commit()
        other_company_id = other.id

    await _seed_ready_document_with_chunk(
        session_factory,
        other_company_id,
        qdrant_wrapper,
        embedder,
        text="Confidential Tenant B pricing info",
        title="Tenant B Pricing",
    )

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/kb/search",
        headers=_hdr(token),
        json={"query": "Confidential Tenant B pricing info", "limit": 5},
    )
    assert resp.status_code == 200
    # The tenant B chunk lives in a different collection; A's search returns nothing.
    assert resp.json()["items"] == []


async def test_document_detail_hidden_across_tenants(
    client: TestClient,
    seeded: dict[str, Any],
    session_factory: Any,
    embedder: FakeEmbeddingClient,
    qdrant_wrapper: QdrantWrapper,
) -> None:
    """GET /kb/documents/{id} must 404 when the doc belongs to another company."""

    from utl_shared.models import Company
    from utl_shared.models.enums import CompanyStatus

    other_company_id: uuid.UUID
    async with session_factory() as session:
        other = Company(slug="other2", name="Other 2", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.commit()
        other_company_id = other.id

    stray_doc_id = await _seed_ready_document_with_chunk(
        session_factory,
        other_company_id,
        qdrant_wrapper,
        embedder,
        text="secret",
        title="Secret",
    )

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get(f"/api/v1/kb/documents/{stray_doc_id}", headers=_hdr(token))
    assert resp.status_code == 404
