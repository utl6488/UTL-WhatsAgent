"""/users routes + invite issuance/acceptance.

Grouped in one module because the invite lifecycle is inseparable from user CRUD —
issuing an invite is "creating a pending user" and accepting one materializes them.
The accept endpoint sits alongside `/auth/*` conceptually but here so it stays close
to the user model.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Company, Role, User, UserRole
from utl_shared.models.enums import UserStatus

from app.api.v1.users.schemas import (
    InviteAcceptRequest,
    InviteAcceptResponse,
    InviteCreateRequest,
    InviteResponse,
    RoleAssignmentRequest,
    UserListResponse,
    UserResponse,
    UserUpdateRequest,
)
from app.core.settings import get_settings
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.deps.services import get_email_sender, get_invite_service, get_system_session
from app.email.sender import EmailSender
from app.email.templates import render_invite_email
from app.services.audit import record_audit
from app.services.notification_service import notify
from app.services.invite_service import (
    DuplicateInviteError,
    InviteAlreadyUsedError,
    InviteExpiredError,
    InviteInvalidError,
    InviteService,
    UserAlreadyExistsError,
    load_role_by_id,
)

router = APIRouter(prefix="/users", tags=["users"])
invites_router = APIRouter(prefix="/invites", tags=["invites"])


# ---- helpers ---------------------------------------------------------------


async def _load_user(session: AsyncSession, user_id: uuid.UUID, company_id: uuid.UUID) -> User:
    row = (
        await session.scalars(
            select(User)
            .where(User.id == user_id, User.company_id == company_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "user.not_found", "message": "User not found"}},
        )
    return row


async def _roles_of(session: AsyncSession, user_id: uuid.UUID) -> list[str]:
    names = (
        await session.scalars(
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()
    return sorted(set(names))


async def _to_response(session: AsyncSession, user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        status=user.status,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        roles=await _roles_of(session, user.id),
    )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ---- /users CRUD ------------------------------------------------------------


@router.get("", response_model=UserListResponse, dependencies=[Depends(require("user:read"))])
async def list_users(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> UserListResponse:
    rows = (
        await session.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.email))
    ).all()
    items = [await _to_response(session, r) for r in rows]
    return UserListResponse(items=items)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require("user:read"))],
)
async def get_user(
    user_id: uuid.UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> UserResponse:
    row = await _load_user(session, user_id, user.company_id)
    return await _to_response(session, row)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require("user:update"))],
)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> UserResponse:
    row = await _load_user(session, user_id, user.company_id)

    changed: dict[str, object] = {}
    if payload.full_name is not None and payload.full_name != row.full_name:
        changed["full_name"] = True
        row.full_name = payload.full_name
    if payload.status is not None and payload.status != row.status:
        changed["status"] = payload.status.value
        row.status = payload.status

    if changed:
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="user.update",
            resource_type="user",
            resource_id=str(row.id),
            details={"changed": changed},
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    return await _to_response(session, row)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require("user:update"))],
)
async def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    if user_id == user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "user.self_deactivate",
                    "message": "A user cannot deactivate their own account",
                }
            },
        )
    row = await _load_user(session, user_id, user.company_id)
    row.status = UserStatus.DEACTIVATED
    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="user.deactivate",
        resource_type="user",
        resource_id=str(row.id),
        details={"email": row.email},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


# ---- Role assignment -------------------------------------------------------


@router.post(
    "/{user_id}/roles",
    response_model=UserResponse,
    dependencies=[Depends(require("role:manage"))],
)
async def assign_role(
    user_id: uuid.UUID,
    payload: RoleAssignmentRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> UserResponse:
    row = await _load_user(session, user_id, user.company_id)
    role = await load_role_by_id(session, role_id=payload.role_id, company_id=user.company_id)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "role.not_found", "message": "Role not found"}},
        )

    existing = (
        await session.scalars(
            select(UserRole)
            .where(UserRole.user_id == row.id, UserRole.role_id == role.id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing is None:
        session.add(UserRole(user_id=row.id, role_id=role.id, assigned_by=user.user_id))
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="user.role.assign",
            resource_type="user",
            resource_id=str(row.id),
            details={"role_id": str(role.id), "role_name": role.name},
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    await session.flush()
    return await _to_response(session, row)


@router.delete(
    "/{user_id}/roles/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require("role:manage"))],
)
async def revoke_role(
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    row = await _load_user(session, user_id, user.company_id)

    existing = (
        await session.scalars(
            select(UserRole)
            .where(UserRole.user_id == row.id, UserRole.role_id == role_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing is None:
        return  # idempotent
    await session.delete(existing)
    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="user.role.revoke",
        resource_type="user",
        resource_id=str(row.id),
        details={"role_id": str(role_id)},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


# ---- Invite issuance -------------------------------------------------------


@router.post(
    "/invite",
    response_model=InviteResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("user:invite"))],
)
async def create_invite(
    payload: InviteCreateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    invite_service: Annotated[InviteService, Depends(get_invite_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> InviteResponse:
    role = await load_role_by_id(session, role_id=payload.role_id, company_id=user.company_id)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "role.not_found", "message": "Role not found"}},
        )

    try:
        issued = await invite_service.issue(
            session,
            company_id=user.company_id,
            email=payload.email,
            role_id=role.id,
            invited_by=user.user_id,
        )
    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "invite.user_exists",
                    "message": "That email already belongs to a user in this tenant",
                }
            },
        ) from exc
    except DuplicateInviteError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "invite.duplicate",
                    "message": "An outstanding invite already exists for that email",
                }
            },
        ) from exc

    company = await session.get(Company, user.company_id)
    inviter = await session.get(User, user.user_id)
    settings = get_settings()
    accept_url = f"{settings.public_base_url.rstrip('/')}/accept-invite?token={issued.token}"
    message = render_invite_email(
        to=payload.email,
        company_name=company.name if company else "your team",
        inviter_name=inviter.full_name if inviter else None,
        role_name=role.name,
        accept_url=accept_url,
        expires_in_hours=settings.invite_token_ttl_hours,
    )
    email_sender.send(message)

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="user.invite.create",
        resource_type="invite",
        resource_id=str(issued.invite_id),
        details={"email": payload.email, "role_id": str(role.id)},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    await notify(
        session,
        company_id=user.company_id,
        user_id=None,
        type="user_invited",
        title=f"Invitation sent to {payload.email}",
        body=f"{role.name.title()} invite issued by team admin.",
        payload={"invite_id": str(issued.invite_id), "role_id": str(role.id)},
    )
    return InviteResponse(
        id=issued.invite_id,
        email=payload.email,
        role_id=role.id,
        expires_at=issued.expires_at,
        accept_url=accept_url,
    )


# ---- Invite acceptance (public) --------------------------------------------


@invites_router.post(
    "/accept",
    response_model=InviteAcceptResponse,
    status_code=status.HTTP_200_OK,
)
async def accept_invite(
    payload: InviteAcceptRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_system_session)],
    invite_service: Annotated[InviteService, Depends(get_invite_service)],
) -> InviteAcceptResponse:
    try:
        accepted = await invite_service.accept(
            session,
            token=payload.token,
            full_name=payload.full_name,
            password=payload.password,
        )
    except InviteExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"error": {"code": "invite.expired", "message": "Invite expired"}},
        ) from exc
    except InviteAlreadyUsedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": {"code": "invite.used", "message": "Invite already used"}},
        ) from exc
    except InviteInvalidError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "invite.invalid", "message": str(exc)}},
        ) from exc
    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "invite.user_exists",
                    "message": "That email already belongs to a user in this tenant",
                }
            },
        ) from exc

    record_audit(
        session,
        company_id=accepted.company_id,
        actor_user_id=accepted.user_id,
        action="user.invite.accept",
        resource_type="user",
        resource_id=str(accepted.user_id),
        details={"role_id": str(accepted.role_id), "email": accepted.email},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return InviteAcceptResponse(
        user_id=accepted.user_id,
        company_id=accepted.company_id,
        email=accepted.email,
    )


__all__ = ["invites_router", "router"]
