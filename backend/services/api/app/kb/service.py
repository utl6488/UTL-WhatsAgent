"""KB business logic: upload a file, fetch a URL, kick off ingestion.

The router stays a thin HTTP shim; this service owns:

* Object store write.
* `kb_documents` row creation + dedupe on `content_sha256`.
* Publishing the `kb.ingest` job so the worker takes over.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import KbDocument
from utl_shared.models.enums import KbDocumentStatus, KbSourceType

from app.kb.object_store import ObjectStore
from app.kb.publisher import KbIngestJob, KbIngestPublisher
from app.kb.ssrf import ensure_url_safe

# Bytes-per-file cap. Chosen high enough for reasonable PDFs, low enough that we don't
# eat a megabyte per second on background workers if a caller lies about `Content-Length`.
_MAX_BYTES = 25 * 1024 * 1024


class KbSourceError(Exception):
    """User-facing error while ingesting a URL / upload (bad size, MIME, fetch failure)."""


@dataclass(frozen=True, slots=True)
class UploadOutcome:
    document: KbDocument
    fresh: bool  # True if this is a new document, False if we deduped to an existing one


class KbIngestService:
    def __init__(
        self,
        *,
        object_store: ObjectStore,
        publisher: KbIngestPublisher,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._store = object_store
        self._publisher = publisher
        # http_client is injected by tests; production uses a lazily-constructed client
        # so we don't allocate one per request.
        self._http_client = http_client

    async def upload_bytes(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        title: str,
        body: bytes,
        mime_type: str | None,
        source_type: KbSourceType = KbSourceType.UPLOAD,
        source_uri: str | None = None,
        correlation_id: str,
    ) -> UploadOutcome:
        if len(body) > _MAX_BYTES:
            raise KbSourceError(f"upload exceeds max size ({len(body)} > {_MAX_BYTES} bytes)")
        if not body:
            raise KbSourceError("upload body is empty")

        content_sha = hashlib.sha256(body).hexdigest()

        existing = (
            await session.scalars(
                select(KbDocument).where(
                    KbDocument.company_id == company_id,
                    KbDocument.content_sha256 == content_sha,
                )
            )
        ).one_or_none()
        if existing is not None:
            return UploadOutcome(document=existing, fresh=False)

        doc = KbDocument(
            company_id=company_id,
            title=title,
            source_type=source_type,
            source_uri=source_uri,
            content_sha256=content_sha,
            mime_type=mime_type,
            size_bytes=len(body),
            status=KbDocumentStatus.UPLOADED,
        )
        session.add(doc)
        await session.flush()

        object_key = _object_key(company_id, doc.id, title)
        await self._store.put(object_key, body, content_type=mime_type)
        doc.object_key = object_key

        await self._publisher.publish(
            KbIngestJob(
                company_id=company_id,
                document_id=doc.id,
                object_key=object_key,
                source_type=source_type.value,
                source_uri=source_uri,
                mime_type=mime_type,
                correlation_id=correlation_id,
            )
        )
        return UploadOutcome(document=doc, fresh=True)

    async def upload_url(
        self,
        session: AsyncSession,
        *,
        company_id: uuid.UUID,
        url: str,
        title: str | None,
        correlation_id: str,
    ) -> UploadOutcome:
        ensure_url_safe(url)
        client = self._http_client or httpx.AsyncClient(timeout=10.0)
        owns_client = self._http_client is None
        try:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            body = response.content
            mime_type = response.headers.get("content-type", "").split(";")[0].strip() or None
        except httpx.HTTPError as exc:
            raise KbSourceError(f"failed to fetch URL: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

        # After fetch, run SSRF check on the final URL (post-redirect) too.
        ensure_url_safe(str(response.url))

        return await self.upload_bytes(
            session,
            company_id=company_id,
            title=title or _default_title_from_url(url),
            body=body,
            mime_type=mime_type,
            source_type=KbSourceType.URL,
            source_uri=url,
            correlation_id=correlation_id,
        )


def _object_key(company_id: uuid.UUID, document_id: uuid.UUID, title: str) -> str:
    safe_title = _slug(title)[:64] or "document"
    return f"kb/{company_id.hex}/{document_id.hex}/{safe_title}"


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-._" else "_" for c in text)


def _default_title_from_url(url: str) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    path = (parsed.path or "").rstrip("/")
    if path:
        return path.rsplit("/", 1)[-1] or parsed.netloc
    return parsed.netloc or url[:64]


__all__ = ["KbIngestService", "KbSourceError", "UploadOutcome"]
