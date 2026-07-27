"""/kb routes.

Upload path is intentionally split between:

* `POST /kb/documents` — multipart file upload.
* `POST /kb/documents/from-url` — server-side URL fetch, SSRF-guarded.

Search and chunk listing are debug endpoints so the operator console can verify
ingestion end-to-end; they are not part of the LLM retrieval pipeline (that lives in
the ai-worker, Phase 8+).
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import KbChunk, KbDocument
from utl_shared.rag import EmbeddingClient, QdrantWrapper

from app.api.v1.kb.schemas import (
    KbChunkListResponse,
    KbChunkResponse,
    KbDocumentListResponse,
    KbDocumentResponse,
    KbDocumentUploadUrlRequest,
    KbSearchHit,
    KbSearchRequest,
    KbSearchResponse,
)
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.deps.services import (
    get_embedding_client,
    get_kb_service,
    get_qdrant_wrapper,
    get_semantic_cache_invalidator,
)
from app.kb.service import KbIngestService, KbSourceError
from app.kb.ssrf import SsrfViolationError
from app.services.audit import record_audit
from app.services.semantic_cache_invalidator import SemanticCacheInvalidator

router = APIRouter(prefix="/kb", tags=["kb"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _load_document(
    session: AsyncSession, document_id: uuid.UUID, company_id: uuid.UUID
) -> KbDocument:
    row = (
        await session.scalars(
            select(KbDocument).where(
                KbDocument.id == document_id,
                KbDocument.company_id == company_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "kb.document.not_found", "message": "Document not found"}},
        )
    return row


# ---- Documents CRUD -------------------------------------------------------


@router.get(
    "/documents",
    response_model=KbDocumentListResponse,
    dependencies=[Depends(require("kb:read"))],
)
async def list_documents(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> KbDocumentListResponse:
    rows = (await session.scalars(select(KbDocument).order_by(KbDocument.created_at.desc()))).all()
    return KbDocumentListResponse(items=[KbDocumentResponse.model_validate(r) for r in rows])


@router.get(
    "/documents/{document_id}",
    response_model=KbDocumentResponse,
    dependencies=[Depends(require("kb:read"))],
)
async def get_document(
    document_id: uuid.UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> KbDocumentResponse:
    row = await _load_document(session, document_id, user.company_id)
    return KbDocumentResponse.model_validate(row)


@router.post(
    "/documents",
    response_model=KbDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("kb:write"))],
)
async def upload_document(
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    service: Annotated[KbIngestService, Depends(get_kb_service)],
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str | None, Form()] = None,
) -> KbDocumentResponse:
    body = await file.read()
    try:
        outcome = await service.upload_bytes(
            session,
            company_id=user.company_id,
            title=title or file.filename or "document",
            body=body,
            mime_type=file.content_type,
            correlation_id=str(uuid.uuid4()),
        )
    except KbSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "kb.upload.rejected", "message": str(exc)}},
        ) from exc

    if outcome.fresh:
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="kb.document.create",
            resource_type="kb_document",
            resource_id=str(outcome.document.id),
            details={
                "title": outcome.document.title,
                "source_type": outcome.document.source_type.value,
                "size_bytes": outcome.document.size_bytes,
            },
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    await session.flush()
    # Pull server-managed timestamp columns fresh so Pydantic doesn't lazy-load after
    # the session closes (see `whatsapp/router.py` for the same pattern).
    await session.refresh(outcome.document, attribute_names=["created_at", "updated_at"])
    return KbDocumentResponse.model_validate(outcome.document)


@router.post(
    "/documents/from-url",
    response_model=KbDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("kb:write"))],
)
async def upload_document_from_url(
    payload: KbDocumentUploadUrlRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    service: Annotated[KbIngestService, Depends(get_kb_service)],
) -> KbDocumentResponse:
    try:
        outcome = await service.upload_url(
            session,
            company_id=user.company_id,
            url=str(payload.url),
            title=payload.title,
            correlation_id=str(uuid.uuid4()),
        )
    except SsrfViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "kb.upload.ssrf_blocked", "message": str(exc)}},
        ) from exc
    except KbSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "kb.upload.rejected", "message": str(exc)}},
        ) from exc

    if outcome.fresh:
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="kb.document.create",
            resource_type="kb_document",
            resource_id=str(outcome.document.id),
            details={"source_type": "url", "url": str(payload.url)},
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    await session.flush()
    await session.refresh(outcome.document, attribute_names=["created_at", "updated_at"])
    return KbDocumentResponse.model_validate(outcome.document)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require("kb:write"))],
)
async def delete_document(
    document_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    qdrant: Annotated[QdrantWrapper, Depends(get_qdrant_wrapper)],
    invalidator: Annotated[SemanticCacheInvalidator, Depends(get_semantic_cache_invalidator)],
) -> None:
    doc = await _load_document(session, document_id, user.company_id)

    chunks = (await session.scalars(select(KbChunk).where(KbChunk.document_id == doc.id))).all()
    point_ids = [c.qdrant_point_id for c in chunks]
    if point_ids:
        await qdrant.delete_document(user.company_id, point_ids)

    await session.delete(doc)

    # KB changed → previously-cached answers may reference stale facts; drop them.
    cache_dropped = await invalidator.invalidate_company(session, company_id=user.company_id)

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="kb.document.delete",
        resource_type="kb_document",
        resource_id=str(document_id),
        details={"chunk_count": len(point_ids), "semcache_dropped": cache_dropped},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.get(
    "/documents/{document_id}/chunks",
    response_model=KbChunkListResponse,
    dependencies=[Depends(require("kb:read"))],
)
async def list_chunks(
    document_id: uuid.UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> KbChunkListResponse:
    await _load_document(session, document_id, user.company_id)
    rows = (
        await session.scalars(
            select(KbChunk).where(KbChunk.document_id == document_id).order_by(KbChunk.chunk_index)
        )
    ).all()
    return KbChunkListResponse(items=[KbChunkResponse.model_validate(r) for r in rows])


# ---- Search --------------------------------------------------------------


@router.post(
    "/search",
    response_model=KbSearchResponse,
    dependencies=[Depends(require("kb:read"))],
)
async def kb_search(
    payload: KbSearchRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    embedder: Annotated[EmbeddingClient, Depends(get_embedding_client)],
    qdrant: Annotated[QdrantWrapper, Depends(get_qdrant_wrapper)],
) -> KbSearchResponse:
    embed = await embedder.embed(payload.query)
    hits = await qdrant.search(user.company_id, vector=embed.vector, limit=payload.limit)
    return KbSearchResponse(
        items=[KbSearchHit(point_id=h.point_id, score=h.score, payload=h.payload) for h in hits],
        query=payload.query,
        embedding_model=embed.model,
    )


__all__ = ["router"]
