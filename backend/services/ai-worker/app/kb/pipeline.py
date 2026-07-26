"""KB ingestion pipeline: object-store fetch → text → chunk → embed → Qdrant + Postgres.

The pipeline is stateless; it takes an already-loaded `KbDocument`, the raw bytes, and
performs the ingestion. State transitions on the document row:

    uploaded → chunking → embedding → ready
                                     → failed  (from any step)

Callers are expected to run this inside a session that's committed on their behalf.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import KbChunk, KbDocument
from utl_shared.models.enums import KbDocumentStatus
from utl_shared.observability import get_logger
from utl_shared.rag import EmbeddingClient, QdrantWrapper

from app.kb.chunker import chunk_text
from app.kb.extractor import extract_text_from_bytes

_log = get_logger(__name__)


class KbIngestError(Exception):
    """Raised when ingest fails after status has been flipped to FAILED."""


async def ingest_document(
    document: KbDocument,
    body: bytes,
    *,
    session: AsyncSession,
    embedder: EmbeddingClient,
    qdrant: QdrantWrapper,
    target_tokens: int = 400,
    overlap_tokens: int = 60,
) -> int:
    """Run the full pipeline. Returns the number of chunks written.

    On failure the document row is flipped to FAILED with the error text captured, and
    a `KbIngestError` is raised so the caller can nack.
    """

    try:
        # 1. Extract text.
        document.status = KbDocumentStatus.CHUNKING
        await session.flush()

        text = extract_text_from_bytes(body, mime_type=document.mime_type)
        if not text.strip():
            raise KbIngestError("no extractable text in document")

        # 2. Chunk.
        chunks = chunk_text(text, target_tokens=target_tokens, overlap_tokens=overlap_tokens)
        if not chunks:
            raise KbIngestError("chunker produced zero chunks")

        # 3. Purge any pre-existing chunks (a re-ingest replaces them wholesale).
        old_qdrant_ids = list(
            (
                await session.scalars(
                    select(KbChunk.qdrant_point_id).where(KbChunk.document_id == document.id)
                )
            ).all()
        )
        if old_qdrant_ids:
            await qdrant.delete_document(document.company_id, old_qdrant_ids)
            await session.execute(delete(KbChunk).where(KbChunk.document_id == document.id))

        # 4. Embed + upsert each chunk.
        document.status = KbDocumentStatus.EMBEDDING
        await session.flush()

        model_used: str = ""
        for chunk in chunks:
            embedding = await embedder.embed(chunk.text)
            model_used = embedding.model
            point_id = uuid.uuid4().hex
            payload = {
                "company_id": str(document.company_id),
                "document_id": str(document.id),
                "chunk_index": chunk.index,
                "text": chunk.text,
                "token_count": chunk.token_count,
                "title": document.title,
            }
            await qdrant.upsert_chunk(
                document.company_id,
                point_id=point_id,
                vector=embedding.vector,
                payload=payload,
            )
            session.add(
                KbChunk(
                    company_id=document.company_id,
                    document_id=document.id,
                    chunk_index=chunk.index,
                    text=chunk.text,
                    token_count=chunk.token_count,
                    embedding_model=embedding.model,
                    qdrant_point_id=point_id,
                    chunk_metadata={"chunk_index": chunk.index},
                )
            )

        # 5. Ready.
        document.status = KbDocumentStatus.READY
        document.ready_at = datetime.now(UTC)
        document.doc_metadata = {
            **(document.doc_metadata or {}),
            "chunk_count": len(chunks),
            "embedding_model": model_used,
        }
        return len(chunks)
    except KbIngestError as exc:
        document.status = KbDocumentStatus.FAILED
        document.error = str(exc)
        _log.warning(
            "kb.ingest.failed",
            document_id=str(document.id),
            company_id=str(document.company_id),
            reason=str(exc),
        )
        raise
    except Exception as exc:
        document.status = KbDocumentStatus.FAILED
        document.error = f"{type(exc).__name__}: {exc}"
        _log.exception("kb.ingest.crashed", document_id=str(document.id))
        raise KbIngestError(str(exc)) from exc


__all__ = ["KbIngestError", "ingest_document"]
