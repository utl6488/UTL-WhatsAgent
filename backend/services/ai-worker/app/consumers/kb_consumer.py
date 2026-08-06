"""Consumer for `kb.ingest.q`.

Handles a single `KbIngestJob` payload: loads the document row, fetches the object
from S3, runs the ingest pipeline. On success the DB txn commits (rows added, status
flipped to READY). On failure the txn commits too (status FAILED + error text
persisted) so the operator can see the problem in the API.
"""

from __future__ import annotations

import uuid

import orjson
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.messaging import NotificationBus
from utl_shared.models import KbDocument
from utl_shared.models.enums import KbDocumentStatus
from utl_shared.notifications import notify
from utl_shared.observability import get_logger
from utl_shared.rag import EmbeddingClient, QdrantWrapper

from app.kb.pipeline import KbIngestError, ingest_document

_log = get_logger(__name__)


class InvalidKbIngestJobError(Exception):
    """Job payload did not deserialize into a `KbIngestPayload`."""


class KbIngestPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    company_id: uuid.UUID
    document_id: uuid.UUID
    object_key: str
    source_type: str
    source_uri: str | None = None
    mime_type: str | None = None


class ObjectFetcher:
    """Minimal protocol we need from the object store — same shape as ObjectStore."""

    async def get(self, key: str) -> bytes:  # pragma: no cover - Protocol shape
        raise NotImplementedError


class KbIngestConsumer:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        object_fetcher: ObjectFetcher,
        embedder: EmbeddingClient,
        qdrant: QdrantWrapper,
        target_tokens: int = 400,
        overlap_tokens: int = 60,
        notification_bus: NotificationBus | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._fetcher = object_fetcher
        self._embedder = embedder
        self._qdrant = qdrant
        self._target_tokens = target_tokens
        self._overlap_tokens = overlap_tokens
        self._notification_bus = notification_bus

    async def handle(self, body: bytes, correlation_id: str) -> bool:
        job = _parse_job(body)
        content = await self._fetcher.get(job.object_key)

        async with self._session_factory() as session:
            document = (
                await session.scalars(select(KbDocument).where(KbDocument.id == job.document_id))
            ).one_or_none()
            if document is None:
                _log.warning(
                    "kb.ingest.doc_missing",
                    document_id=str(job.document_id),
                    correlation_id=correlation_id,
                )
                return False

            try:
                chunk_count = await ingest_document(
                    document,
                    content,
                    session=session,
                    embedder=self._embedder,
                    qdrant=self._qdrant,
                    target_tokens=self._target_tokens,
                    overlap_tokens=self._overlap_tokens,
                )
            except KbIngestError:
                # Persist the FAILED status before re-raising for the AMQP nack.
                await session.commit()
                raise

            # Tray broadcast for every operator in the tenant — matches the
            # "KB document ready" toast the frontend renders.
            await notify(
                session,
                company_id=job.company_id,
                user_id=None,
                type="kb_indexed",
                title="Knowledge base document ready",
                body=f"{chunk_count} chunk(s) indexed and available for retrieval.",
                payload={
                    "document_id": str(job.document_id),
                    "chunk_count": chunk_count,
                    "source_type": job.source_type,
                },
                bus=self._notification_bus,
            )

            await session.commit()

        _log.info(
            "kb.ingest.completed",
            document_id=str(job.document_id),
            company_id=str(job.company_id),
            correlation_id=correlation_id,
            chunk_count=chunk_count,
            status=KbDocumentStatus.READY.value,
        )
        return True


def _parse_job(body: bytes) -> KbIngestPayload:
    try:
        data = orjson.loads(body)
    except orjson.JSONDecodeError as exc:
        raise InvalidKbIngestJobError(f"body is not valid JSON: {exc}") from exc
    try:
        return KbIngestPayload.model_validate(data)
    except ValidationError as exc:
        raise InvalidKbIngestJobError(f"payload failed validation: {exc}") from exc


__all__ = ["InvalidKbIngestJobError", "KbIngestConsumer", "KbIngestPayload", "ObjectFetcher"]
