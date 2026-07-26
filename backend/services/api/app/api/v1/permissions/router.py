"""/permissions — static catalog listing."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Permission

from app.deps.auth import require
from app.deps.db import get_tenant_session

router = APIRouter(prefix="/permissions", tags=["permissions"])


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    description: str | None


class PermissionListResponse(BaseModel):
    items: list[PermissionResponse]


@router.get(
    "", response_model=PermissionListResponse, dependencies=[Depends(require("permission:read"))]
)
async def list_permissions(
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> PermissionListResponse:
    rows = (
        await session.scalars(
            select(Permission).order_by(Permission.code).execution_options(skip_tenant_filter=True)
        )
    ).all()
    return PermissionListResponse(items=[PermissionResponse.model_validate(r) for r in rows])


__all__ = ["router"]
