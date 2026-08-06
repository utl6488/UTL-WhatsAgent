"""/prompts routes — prompt registry with versioning + publish → invalidation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import AiConfig, Prompt

from app.api.v1.prompts.schemas import (
    PromptCreateRequest,
    PromptListResponse,
    PromptResponse,
    PromptVersionCreateRequest,
)
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.deps.services import get_semantic_cache_invalidator
from app.services.audit import record_audit
from app.services.notification_service import notify
from app.services.semantic_cache_invalidator import SemanticCacheInvalidator

router = APIRouter(prefix="/prompts", tags=["prompts"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _load_prompt(
    session: AsyncSession, prompt_id: uuid.UUID, company_id: uuid.UUID
) -> Prompt:
    row = (
        await session.scalars(
            select(Prompt).where(
                Prompt.id == prompt_id,
                Prompt.company_id == company_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "prompt.not_found", "message": "Prompt not found"}},
        )
    return row


@router.get(
    "",
    response_model=PromptListResponse,
    dependencies=[Depends(require("company:read"))],
)
async def list_prompts(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> PromptListResponse:
    rows = (
        await session.scalars(select(Prompt).order_by(Prompt.name, Prompt.version.desc()))
    ).all()
    return PromptListResponse(items=[PromptResponse.model_validate(r) for r in rows])


@router.post(
    "",
    response_model=PromptResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("company:update"))],
)
async def create_prompt(
    payload: PromptCreateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> PromptResponse:
    # Enforce uniqueness on (company, name, version=1) — reject if a v1 already exists.
    existing = (
        await session.scalars(
            select(Prompt).where(
                Prompt.company_id == user.company_id,
                Prompt.name == payload.name,
            )
        )
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "prompt.name_conflict",
                    "message": f"prompt name '{payload.name}' already exists",
                }
            },
        )

    row = Prompt(
        company_id=user.company_id,
        name=payload.name,
        version=1,
        system_message=payload.system_message,
        user_template=payload.user_template,
        metadata_json=payload.metadata_json,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row, attribute_names=["created_at", "updated_at"])

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="prompt.create",
        resource_type="prompt",
        resource_id=str(row.id),
        details={"name": row.name},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    return PromptResponse.model_validate(row)


@router.post(
    "/{prompt_id}/versions",
    response_model=PromptResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("company:update"))],
)
async def create_prompt_version(
    prompt_id: uuid.UUID,
    payload: PromptVersionCreateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> PromptResponse:
    head = await _load_prompt(session, prompt_id, user.company_id)

    latest_version = (
        await session.scalars(
            select(Prompt.version)
            .where(
                Prompt.company_id == user.company_id,
                Prompt.name == head.name,
            )
            .order_by(Prompt.version.desc())
        )
    ).first() or head.version

    row = Prompt(
        company_id=user.company_id,
        name=head.name,
        version=latest_version + 1,
        system_message=payload.system_message,
        user_template=payload.user_template,
        metadata_json=payload.metadata_json,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row, attribute_names=["created_at", "updated_at"])

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="prompt.version.create",
        resource_type="prompt",
        resource_id=str(row.id),
        details={"name": row.name, "version": row.version},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    return PromptResponse.model_validate(row)


@router.post(
    "/{prompt_id}/publish",
    response_model=PromptResponse,
    dependencies=[Depends(require("company:update"))],
)
async def publish_prompt(
    prompt_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    invalidator: Annotated[SemanticCacheInvalidator, Depends(get_semantic_cache_invalidator)],
) -> PromptResponse:
    row = await _load_prompt(session, prompt_id, user.company_id)

    # Flip AiConfig.active_prompt_id to this version (lazy-create the config if missing).
    config = (
        await session.scalars(
            select(AiConfig)
            .where(AiConfig.company_id == user.company_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if config is None:
        config = AiConfig(company_id=user.company_id, active_prompt_id=row.id)
        session.add(config)
        await session.flush()
    else:
        config.active_prompt_id = row.id

    row.published_at = datetime.now(UTC)
    await session.flush()

    # Every version of this prompt name is its own Prompt row, so cache entries may be
    # scoped to any of them. Gather the whole family so invalidation evicts everything
    # except the newly-published (id, version) tuple.
    family_ids = list(
        (
            await session.scalars(
                select(Prompt.id).where(
                    Prompt.company_id == user.company_id,
                    Prompt.name == row.name,
                )
            )
        ).all()
    )
    dropped = await invalidator.invalidate_prompt(
        session,
        company_id=user.company_id,
        prompt_id=row.id,
        keep_version=row.version,
        prompt_family=family_ids,
    )

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="prompt.publish",
        resource_type="prompt",
        resource_id=str(row.id),
        details={"name": row.name, "version": row.version, "cache_dropped": dropped},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    await notify(
        session,
        company_id=user.company_id,
        user_id=None,
        type="prompt_published",
        title=f"Prompt '{row.name}' v{row.version} is live",
        body=f"The AI assistant is now using version {row.version} of '{row.name}'.",
        payload={"prompt_id": str(row.id), "version": row.version},
    )

    await session.refresh(row, attribute_names=["created_at", "updated_at"])
    return PromptResponse.model_validate(row)


__all__ = ["router"]
