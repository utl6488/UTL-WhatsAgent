"""/companies routes.

`current` variants are the self-serve endpoints tenants call from their admin console.
Platform-wide admin routes (`/admin/companies/*`) arrive in a later phase.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Company

from app.api.v1.companies.schemas import CompanyResponse, CompanyUpdateRequest
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.services.audit import record_audit

router = APIRouter(prefix="/companies", tags=["companies"])


async def _load_current_company(session: AsyncSession, company_id: uuid.UUID) -> Company:
    row = (
        await session.scalars(
            select(Company)
            .where(Company.id == company_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "company.not_found", "message": "Company not found"}},
        )
    return row


@router.get(
    "/current",
    response_model=CompanyResponse,
    dependencies=[Depends(require("company:read"))],
)
async def get_current_company(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> Company:
    return await _load_current_company(session, user.company_id)


@router.patch(
    "/current",
    response_model=CompanyResponse,
    dependencies=[Depends(require("company:update"))],
)
async def update_current_company(
    payload: CompanyUpdateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> Company:
    company = await _load_current_company(session, user.company_id)

    changed: dict[str, object] = {}
    if payload.name is not None and payload.name != company.name:
        changed["name"] = payload.name
        company.name = payload.name
    if payload.settings is not None:
        # PATCH semantics: shallow-merge the provided dict into existing settings.
        merged = dict(company.settings)
        merged.update(payload.settings)
        if merged != company.settings:
            changed["settings"] = list(payload.settings.keys())
            company.settings = merged

    if changed:
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="company.update",
            resource_type="company",
            resource_id=str(company.id),
            details={"changed": changed},
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )

    return company


__all__ = ["router"]
