"""/whatsapp/accounts — tenant-managed WABA phone registrations.

Access tokens land encrypted at rest via `TokenCipher` (Fernet + HKDF-of-KEK). The
webhook_verify_token stays plaintext because the gateway needs to compare it to Meta's
`hub.verify_token` query string parameter without a decryption step per request.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import WhatsAppAccount
from utl_shared.models.enums import WhatsAppChannelType

from app.api.v1.whatsapp.schemas import (
    WhatsAppAccountCreateRequest,
    WhatsAppAccountListResponse,
    WhatsAppAccountResponse,
    WhatsAppAccountUpdateRequest,
)
from app.core.settings import get_settings
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.deps.services import get_token_cipher
from app.security.tokens import TokenCipher
from app.services.audit import record_audit

router = APIRouter(prefix="/whatsapp/accounts", tags=["whatsapp"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _load_account(
    session: AsyncSession, account_id: uuid.UUID, company_id: uuid.UUID
) -> WhatsAppAccount:
    row = (
        await session.scalars(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == account_id,
                WhatsAppAccount.company_id == company_id,
                WhatsAppAccount.deleted_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "whatsapp.account.not_found",
                    "message": "WhatsApp account not found",
                }
            },
        )
    return row


@router.get(
    "",
    response_model=WhatsAppAccountListResponse,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def list_accounts(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> WhatsAppAccountListResponse:
    rows = (
        await session.scalars(
            select(WhatsAppAccount)
            .where(WhatsAppAccount.deleted_at.is_(None))
            .order_by(WhatsAppAccount.display_phone)
        )
    ).all()
    return WhatsAppAccountListResponse(
        items=[WhatsAppAccountResponse.model_validate(r) for r in rows]
    )


@router.post(
    "",
    response_model=WhatsAppAccountResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def create_account(
    payload: WhatsAppAccountCreateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    cipher: Annotated[TokenCipher, Depends(get_token_cipher)],
) -> WhatsAppAccountResponse:
    settings = get_settings()

    if payload.channel_type == WhatsAppChannelType.QR_WEB and not settings.enable_qr_channel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "whatsapp.qr.disabled",
                    "message": "QR-code login is not enabled on this deployment",
                }
            },
        )

    if payload.channel_type == WhatsAppChannelType.CLOUD_API:
        # phone_number_id is globally unique — check before insert for a clean 4xx.
        clash = (
            await session.scalars(
                select(WhatsAppAccount)
                .where(WhatsAppAccount.phone_number_id == payload.phone_number_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if clash is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": {
                        "code": "whatsapp.account.phone_taken",
                        "message": "That phone_number_id is already registered",
                    }
                },
            )
        assert payload.phone_number_id is not None  # narrowed by _validate_by_channel
        assert payload.waba_id is not None
        assert payload.access_token is not None
        assert payload.webhook_verify_token is not None
        phone_number_id = payload.phone_number_id
        waba_id = payload.waba_id
        access_token_encrypted = cipher.encrypt(payload.access_token)
        webhook_verify_token = payload.webhook_verify_token
    else:
        # QR channel: fields the Cloud API path treats as required are filled in
        # after pairing. Use a namespaced placeholder for phone_number_id so the
        # global unique constraint still holds (Meta only owns Meta ids, so a
        # `qr:<uuid>` sentinel can never collide with a real phone_number_id).
        placeholder = f"qr:{uuid.uuid4()}"
        phone_number_id = placeholder
        waba_id = ""
        access_token_encrypted = ""
        webhook_verify_token = ""

    account = WhatsAppAccount(
        company_id=user.company_id,
        phone_number_id=phone_number_id,
        waba_id=waba_id,
        display_phone=payload.display_phone,
        display_name=payload.display_name,
        access_token_encrypted=access_token_encrypted,
        webhook_verify_token=webhook_verify_token,
        status="active",
        channel_type=payload.channel_type.value,
    )
    session.add(account)
    await session.flush()

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="whatsapp.account.create",
        resource_type="whatsapp_account",
        resource_id=str(account.id),
        details={
            "phone_number_id": account.phone_number_id,
            "waba_id": account.waba_id,
            "channel_type": account.channel_type,
        },
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return WhatsAppAccountResponse.model_validate(account)


@router.patch(
    "/{account_id}",
    response_model=WhatsAppAccountResponse,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def update_account(
    account_id: uuid.UUID,
    payload: WhatsAppAccountUpdateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    cipher: Annotated[TokenCipher, Depends(get_token_cipher)],
) -> WhatsAppAccountResponse:
    account = await _load_account(session, account_id, user.company_id)

    changed: dict[str, object] = {}
    if payload.display_name is not None and payload.display_name != account.display_name:
        changed["display_name"] = True
        account.display_name = payload.display_name
    if payload.access_token is not None:
        changed["access_token"] = True
        account.access_token_encrypted = cipher.encrypt(payload.access_token)
    if payload.webhook_verify_token is not None:
        changed["webhook_verify_token"] = True
        account.webhook_verify_token = payload.webhook_verify_token
    if payload.status is not None and payload.status != account.status:
        changed["status"] = payload.status
        account.status = payload.status

    if changed:
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="whatsapp.account.update",
            resource_type="whatsapp_account",
            resource_id=str(account.id),
            details={"changed": changed},
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    await session.flush()
    # `onupdate=func.now()` marks `updated_at` as server-refreshed; explicitly reload
    # it so Pydantic doesn't trigger a lazy-load after the session closes.
    await session.refresh(account, attribute_names=["updated_at"])
    return WhatsAppAccountResponse.model_validate(account)


@router.delete(
    "/{account_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def delete_account(
    account_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    account = await _load_account(session, account_id, user.company_id)
    account.deleted_at = datetime.now(UTC)
    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="whatsapp.account.delete",
        resource_type="whatsapp_account",
        resource_id=str(account.id),
        details={"phone_number_id": account.phone_number_id},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


__all__ = ["router"]
