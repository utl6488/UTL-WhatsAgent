"""retrieval — embed the user turn, ask Qdrant for the top-k chunks.

Empty KB is a valid state: we just return with no chunks and let prompt_assembly
render a "no context" version of the prompt.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.observability import get_logger
from utl_shared.rag import EmbeddingClient, QdrantWrapper

from app.ai import get_or_create_default_ai_config
from app.graph.context import PipelineContext, RetrievedChunkView

_log = get_logger(__name__)


async def retrieval(
    ctx: PipelineContext,
    *,
    session: AsyncSession,
    embedder: EmbeddingClient,
    qdrant: QdrantWrapper,
) -> PipelineContext:
    text = ctx.envelope.message.text
    if not text or not text.strip():
        return ctx

    config = await get_or_create_default_ai_config(session, ctx.envelope.company_id)

    embedding = await embedder.embed(text)
    hits = await qdrant.search(
        ctx.envelope.company_id, vector=embedding.vector, limit=config.retrieval_top_k
    )

    min_score = config.retrieval_min_score
    kept: list[RetrievedChunkView] = []
    for hit in hits:
        if hit.score < min_score:
            continue
        payload = hit.payload or {}
        kept.append(
            RetrievedChunkView(
                point_id=hit.point_id,
                score=hit.score,
                text=str(payload.get("text", "")),
                title=payload.get("title"),
                document_id=payload.get("document_id"),
                chunk_index=payload.get("chunk_index"),
            )
        )

    _log.info(
        "retrieval.done",
        correlation_id=ctx.correlation_id,
        company_id=str(ctx.envelope.company_id),
        top_k=config.retrieval_top_k,
        kept=len(kept),
        embedding_model=embedding.model,
    )
    return ctx.model_copy(update={"retrieved_chunks": kept})


__all__ = ["retrieval"]
