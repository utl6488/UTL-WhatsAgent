"""/whatsapp/accounts/{account_id}/qr/* — pairing sessions + realtime QR stream.

Everything in this file gates on `settings.enable_qr_channel`. When the flag is
off, every route 404s so the surface area is invisible to disabled tenants.

* `POST /qr/sessions`               — start a new pairing session; returns session_id + stream_url.
                                       Publishes a `start` command on the QR control channel that
                                       the sibling `whatsapp-qr-gateway` service consumes.
* `GET  /qr/sessions/{id}/stream`   — Server-Sent Events; forwards `qr`, `paired`, `closed`,
                                       `error` frames from the gateway. Mirrors the
                                       `/notifications/stream` shape.
* `DELETE /qr/sessions/{id}`        — cancel a pairing that hasn't paired yet.
* `POST /qr/logout`                 — wipe the account's Baileys auth store; re-scan needed.

The stream terminates cleanly on `paired`, `closed`, or `error`. The client-side
should re-open on transient failures.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated, Any

import orjson
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import (
    InMemoryQrBus,
    QrBus,
    QrControlCommand,
    QrEvent,
)
from utl_shared.models import WhatsAppAccount, WhatsAppQrSession
from utl_shared.models.enums import WhatsAppChannelType, WhatsAppQrSessionStatus

from app.core.settings import get_settings
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.realtime import get_qr_bus
from app.services.audit import record_audit

qr_router = APIRouter(prefix="/whatsapp/accounts", tags=["whatsapp-qr"])


_LIVE_STATUSES = (
    WhatsAppQrSessionStatus.PENDING.value,
    WhatsAppQrSessionStatus.AWAITING_SCAN.value,
    WhatsAppQrSessionStatus.PAIRING.value,
    WhatsAppQrSessionStatus.CONNECTED.value,
)
_TERMINAL_TYPES = frozenset({"paired", "closed", "error"})


def _require_qr_enabled() -> None:
    if not get_settings().enable_qr_channel:
        # 404 (not 403) so the surface is invisible to disabled tenants.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "whatsapp.qr.disabled",
                    "message": "QR-code login is not enabled on this deployment",
                }
            },
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _load_qr_account(
    session: AsyncSession,
    account_id: uuid.UUID,
    company_id: uuid.UUID,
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
    if row.channel_type != WhatsAppChannelType.QR_WEB.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "whatsapp.qr.wrong_channel",
                    "message": "This account is not on the QR channel",
                }
            },
        )
    return row


async def _find_live_session(
    session: AsyncSession, account_id: uuid.UUID
) -> WhatsAppQrSession | None:
    return (
        await session.scalars(
            select(WhatsAppQrSession).where(
                WhatsAppQrSession.whatsapp_account_id == account_id,
                WhatsAppQrSession.status.in_(_LIVE_STATUSES),
            )
        )
    ).one_or_none()


# ---- Session start / stop / logout -----------------------------------------


@qr_router.post(
    "/{account_id}/qr/sessions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def start_qr_session(
    account_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    risk_acknowledged: Annotated[bool, Query(alias="riskAcknowledged")] = False,
) -> dict[str, Any]:
    """Start a new pairing session.

    The client must have shown the risk-warning dialog and gotten user consent
    before calling this — `?riskAcknowledged=true` is a hard requirement (we
    persist the ack timestamp on the session row so post-hoc audit can prove
    informed consent).
    """

    _require_qr_enabled()
    if not risk_acknowledged:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "whatsapp.qr.risk_not_acknowledged",
                    "message": "riskAcknowledged=true is required to start a QR session",
                }
            },
        )

    account = await _load_qr_account(session, account_id, user.company_id)

    if await _find_live_session(session, account.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "whatsapp.qr.session_already_live",
                    "message": "A pairing session is already in progress for this account",
                }
            },
        )

    qr_session = WhatsAppQrSession(
        company_id=user.company_id,
        whatsapp_account_id=account.id,
        created_by_user_id=user.user_id,
        status=WhatsAppQrSessionStatus.PENDING.value,
        risk_acknowledged_at=datetime.now(UTC),
    )
    session.add(qr_session)
    await session.flush()

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="whatsapp.qr.session.start",
        resource_type="whatsapp_qr_session",
        resource_id=str(qr_session.id),
        details={
            "whatsapp_account_id": str(account.id),
            "risk_acknowledged_at": qr_session.risk_acknowledged_at.isoformat()
            if qr_session.risk_acknowledged_at
            else None,
        },
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    # Signal the gateway to open the WS. Fire-and-forget; the gateway pod that
    # owns the account's shard picks it up.
    await get_qr_bus().publish_control(
        QrControlCommand(
            type="start",
            whatsapp_account_id=account.id,
            session_id=qr_session.id,
            company_id=user.company_id,
        )
    )

    return {
        "sessionId": str(qr_session.id),
        "streamUrl": (
            f"/api/v1/whatsapp/accounts/{account.id}"
            f"/qr/sessions/{qr_session.id}/stream"
        ),
        "status": qr_session.status,
    }


@qr_router.delete(
    "/{account_id}/qr/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def stop_qr_session(
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    """Cancel a pairing session that hasn't yet reached `connected`.

    Idempotent — cancelling an already-terminal session is a no-op. Does NOT
    wipe auth state (that's `logout`); it just closes the current WS.
    """

    _require_qr_enabled()
    account = await _load_qr_account(session, account_id, user.company_id)

    qr_session = (
        await session.scalars(
            select(WhatsAppQrSession).where(
                and_(
                    WhatsAppQrSession.id == session_id,
                    WhatsAppQrSession.whatsapp_account_id == account.id,
                )
            )
        )
    ).one_or_none()
    if qr_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "whatsapp.qr.session_not_found",
                    "message": "QR session not found",
                }
            },
        )

    if qr_session.status in _LIVE_STATUSES:
        qr_session.status = WhatsAppQrSessionStatus.DISCONNECTED.value
        qr_session.ended_at = datetime.now(UTC)
        await get_qr_bus().publish_control(
            QrControlCommand(
                type="stop",
                whatsapp_account_id=account.id,
                session_id=qr_session.id,
                company_id=user.company_id,
            )
        )
        record_audit(
            session,
            company_id=user.company_id,
            actor_user_id=user.user_id,
            action="whatsapp.qr.session.stop",
            resource_type="whatsapp_qr_session",
            resource_id=str(qr_session.id),
            details={"whatsapp_account_id": str(account.id)},
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )


@qr_router.post(
    "/{account_id}/qr/logout",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require("whatsapp:manage"))],
)
async def logout_qr_account(
    account_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> dict[str, Any]:
    """Wipe the account's Baileys auth store. Next connect requires a re-scan.

    Physical deletion happens in the gateway (which also closes the WS); this
    endpoint publishes the control command and flips the current session to
    `logged_out`. Returns 202 because the wipe is async.
    """

    _require_qr_enabled()
    account = await _load_qr_account(session, account_id, user.company_id)

    live = await _find_live_session(session, account.id)
    if live is not None:
        live.status = WhatsAppQrSessionStatus.LOGGED_OUT.value
        live.ended_at = datetime.now(UTC)

    account.qr_paired_at = None
    account.qr_pod_owner = None

    await get_qr_bus().publish_control(
        QrControlCommand(
            type="logout",
            whatsapp_account_id=account.id,
            session_id=live.id if live is not None else None,
            company_id=user.company_id,
        )
    )

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="whatsapp.qr.logged_out",
        resource_type="whatsapp_account",
        resource_id=str(account.id),
        details={"triggered_by_user": True},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    return {"status": "logout_requested"}


# ---- Realtime SSE stream ---------------------------------------------------


def _event_to_frame(event: QrEvent) -> bytes:
    """Format one QrEvent as an SSE frame (`event: {type}\\ndata: {json}\\n\\n`)."""

    payload = orjson.dumps(
        {
            "sessionId": str(event.session_id),
            "type": event.type,
            "payload": event.payload,
            "createdAt": event.created_at.isoformat(),
        }
    )
    return b"event: " + event.type.encode("ascii") + b"\ndata: " + payload + b"\n\n"


async def _subscribe_qr(
    bus: QrBus,
    session_id: uuid.UUID,
) -> tuple[asyncio.Queue[QrEvent], Callable[[], None]]:
    queue: asyncio.Queue[QrEvent] = asyncio.Queue(maxsize=64)

    async def _forward(event: QrEvent) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
            queue.put_nowait(event)

    if isinstance(bus, InMemoryQrBus):
        unsub = bus.subscribe_events(session_id, _forward)
        return queue, unsub

    stop = asyncio.Event()

    async def _pump() -> None:
        async for raw in bus.subscribe_events(session_id, stop=stop):  # type: ignore[attr-defined]
            try:
                event = QrEvent(
                    session_id=uuid.UUID(str(raw["session_id"])),
                    type=str(raw.get("type", "error")),  # type: ignore[arg-type]
                    payload=raw.get("payload") or {},
                )
            except (KeyError, ValueError):
                continue
            await _forward(event)

    pump_task = asyncio.create_task(_pump())

    def _unsub() -> None:
        stop.set()
        pump_task.cancel()

    return queue, _unsub


async def _sse_iterator(
    request: Request,
    bus: QrBus,
    session_id: uuid.UUID,
) -> AsyncIterator[bytes]:
    """Emit SSE frames for a single QR session. Closes on the first terminal frame."""

    queue, unsubscribe = await _subscribe_qr(bus, session_id)
    try:
        yield b": stream opened\n\n"
        while True:
            if await request.is_disconnected():
                return
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15.0)
            except TimeoutError:
                yield b": keepalive\n\n"
                continue
            yield _event_to_frame(event)
            if event.type in _TERMINAL_TYPES:
                return
    finally:
        unsubscribe()


@qr_router.get("/{account_id}/qr/sessions/{session_id}/stream")
async def stream_qr_session(
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> StreamingResponse:
    """SSE stream for one QR session's frames."""

    _require_qr_enabled()
    account = await _load_qr_account(session, account_id, user.company_id)

    exists = (
        await session.scalars(
            select(WhatsAppQrSession.id).where(
                WhatsAppQrSession.id == session_id,
                WhatsAppQrSession.whatsapp_account_id == account.id,
            )
        )
    ).one_or_none()
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "whatsapp.qr.session_not_found",
                    "message": "QR session not found",
                }
            },
        )

    return StreamingResponse(
        _sse_iterator(request, get_qr_bus(), session_id),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


__all__ = ["qr_router"]
