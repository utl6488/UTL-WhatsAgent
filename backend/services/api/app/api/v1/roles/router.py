"""/roles routes.

Callers see two role scopes:

* System roles (`company_id IS NULL`, `is_system=True`) — read-only from a tenant's
  perspective; managed by platform migrations.
* Tenant roles (`company_id = current_company_id`) — full CRUD.

The GET list combines both. Mutations are only permitted on tenant-owned roles.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Permission, Role, RolePermission

from app.api.v1.roles.schemas import (
    RoleCreateRequest,
    RoleListResponse,
    RoleResponse,
    RoleUpdateRequest,
)
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.services.audit import record_audit

router = APIRouter(prefix="/roles", tags=["roles"])


async def _perm_ids_by_code(session: AsyncSession, codes: Iterable[str]) -> dict[str, uuid.UUID]:
    codes = list(dict.fromkeys(codes))  # dedupe preserving order
    if not codes:
        return {}
    rows = (
        await session.scalars(
            select(Permission)
            .where(Permission.code.in_(codes))
            .execution_options(skip_tenant_filter=True)
        )
    ).all()
    found = {r.code: r.id for r in rows}
    missing = [c for c in codes if c not in found]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "role.permission_unknown",
                    "message": "One or more permission codes are unknown",
                    "details": {"missing": missing},
                }
            },
        )
    return found


async def _load_role(session: AsyncSession, role_id: uuid.UUID, company_id: uuid.UUID) -> Role:
    row = (
        await session.scalars(
            select(Role)
            .where(
                Role.id == role_id,
                (Role.company_id == company_id) | (Role.company_id.is_(None)),
            )
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "role.not_found", "message": "Role not found"}},
        )
    return row


async def _codes_for_role(session: AsyncSession, role_id: uuid.UUID) -> list[str]:
    codes = (
        await session.scalars(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()
    return sorted(codes)


async def _role_to_response(session: AsyncSession, role: Role) -> RoleResponse:
    return RoleResponse(
        id=role.id,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        company_id=role.company_id,
        permissions=await _codes_for_role(session, role.id),
    )


def _reject_system_mutation(role: Role) -> None:
    if role.is_system or role.company_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": {
                    "code": "role.system_immutable",
                    "message": "System roles cannot be modified via the API",
                }
            },
        )


@router.get("", response_model=RoleListResponse, dependencies=[Depends(require("role:manage"))])
async def list_roles(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> RoleListResponse:
    rows = (
        await session.scalars(
            select(Role)
            .where((Role.company_id == user.company_id) | (Role.company_id.is_(None)))
            .order_by(Role.is_system.desc(), Role.name)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()
    items = [await _role_to_response(session, r) for r in rows]
    return RoleListResponse(items=items)


@router.post(
    "",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("role:manage"))],
)
async def create_role(
    payload: RoleCreateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> RoleResponse:
    perm_ids = await _perm_ids_by_code(session, payload.permission_codes)

    existing = (
        await session.scalars(
            select(Role)
            .where(Role.company_id == user.company_id, Role.name == payload.name)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "role.name_conflict",
                    "message": f"A role named {payload.name!r} already exists",
                }
            },
        )

    role = Role(
        company_id=user.company_id,
        name=payload.name,
        description=payload.description,
        is_system=False,
    )
    session.add(role)
    await session.flush()

    for perm_id in perm_ids.values():
        session.add(RolePermission(role_id=role.id, permission_id=perm_id))
    await session.flush()

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="role.create",
        resource_type="role",
        resource_id=str(role.id),
        details={"name": role.name, "permissions": sorted(perm_ids.keys())},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return await _role_to_response(session, role)


@router.patch(
    "/{role_id}",
    response_model=RoleResponse,
    dependencies=[Depends(require("role:manage"))],
)
async def update_role(
    role_id: uuid.UUID,
    payload: RoleUpdateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> RoleResponse:
    role = await _load_role(session, role_id, user.company_id)
    _reject_system_mutation(role)

    changed: dict[str, object] = {}
    if payload.name is not None and payload.name != role.name:
        # Uniqueness within tenant.
        clash = (
            await session.scalars(
                select(Role)
                .where(
                    Role.company_id == user.company_id,
                    Role.name == payload.name,
                    Role.id != role.id,
                )
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if clash is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": {
                        "code": "role.name_conflict",
                        "message": f"A role named {payload.name!r} already exists",
                    }
                },
            )
        changed["name"] = payload.name
        role.name = payload.name
    if payload.description is not None and payload.description != role.description:
        changed["description"] = True
        role.description = payload.description

    if payload.permission_codes is not None:
        perm_ids = await _perm_ids_by_code(session, payload.permission_codes)
        await session.execute(
            delete(RolePermission)
            .where(RolePermission.role_id == role.id)
            .execution_options(skip_tenant_filter=True)
        )
        for perm_id in perm_ids.values():
            session.add(RolePermission(role_id=role.id, permission_id=perm_id))
        changed["permissions"] = sorted(perm_ids.keys())

    if changed:
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="role.update",
            resource_type="role",
            resource_id=str(role.id),
            details={"changed": changed},
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
    await session.flush()
    return await _role_to_response(session, role)


@router.delete(
    "/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require("role:manage"))],
)
async def delete_role(
    role_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    role = await _load_role(session, role_id, user.company_id)
    _reject_system_mutation(role)

    await session.delete(role)

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="role.delete",
        resource_type="role",
        resource_id=str(role.id),
        details={"name": role.name},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


__all__ = ["router"]
