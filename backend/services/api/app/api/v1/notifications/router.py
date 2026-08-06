"""/notifications — per-user notification tray + preferences + live SSE stream.

Scoped to the current tenant + user. Rows with `user_id IS NULL` are visible to
every user in the company (broadcast); per-user rows are visible only to that user.
`read_at` is the source of truth; the wire-format `read` boolean is derived.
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
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import (
    InMemoryNotificationBus,
    NotificationBus,
    NotificationEvent,
)
from utl_shared.models import (
    NOTIFICATION_EVENT_TYPES,
    Notification,
    NotificationPreference,
)

from app.api.v1.notifications.schemas import (
    NotificationDTO,
    NotificationPreferenceDTO,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
    NotificationsListResponse,
)
from app.deps.auth import AuthenticatedUser, get_current_user
from app.deps.db import get_tenant_session
from app.realtime import get_notification_bus

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _visibility_filter(user_id: uuid.UUID) -> Any:
    """A user sees rows addressed to them + tenant-broadcast rows."""
    return or_(Notification.user_id == user_id, Notification.user_id.is_(None))


def _to_dto(row: Notification) -> NotificationDTO:
    return NotificationDTO(
        id=row.id,
        type=row.type,  # type: ignore[arg-type]
        title=row.title,
        body=row.body or "",
        created_at=row.created_at,
        read=row.read_at is not None,
    )


@router.get("", response_model=NotificationsListResponse)
async def list_notifications(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> NotificationsListResponse:
    rows = (
        await session.scalars(
            select(Notification)
            .where(_visibility_filter(user.user_id))
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
    ).all()

    total = (
        await session.scalar(
            select(func.count(Notification.id)).where(_visibility_filter(user.user_id))
        )
    ) or 0

    unread = (
        await session.scalar(
            select(func.count(Notification.id)).where(
                and_(_visibility_filter(user.user_id), Notification.read_at.is_(None))
            )
        )
    ) or 0

    return NotificationsListResponse(
        notifications=[_to_dto(r) for r in rows],
        total=int(total),
        unread_count=int(unread),
    )


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_notification_read(
    notification_id: uuid.UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    row = (
        await session.scalars(
            select(Notification).where(
                Notification.id == notification_id,
                _visibility_filter(user.user_id),
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "notification.not_found",
                    "message": "Notification not found",
                }
            },
        )
    if row.read_at is None:
        row.read_at = datetime.now(UTC)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> None:
    await session.execute(
        update(Notification)
        .where(_visibility_filter(user.user_id), Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )


# ---- Preferences ----------------------------------------------------------


def _default_preferences(user_id: uuid.UUID) -> list[NotificationPreferenceDTO]:
    """Sensible defaults for every event type — in-app on, email off."""
    return [
        NotificationPreferenceDTO(
            event_type=event,  # type: ignore[arg-type]
            in_app=True,
            email=False,
        )
        for event in NOTIFICATION_EVENT_TYPES
    ]


@router.get("/preferences", response_model=NotificationPreferencesResponse)
async def get_preferences(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> NotificationPreferencesResponse:
    rows = (
        await session.scalars(
            select(NotificationPreference)
            .where(NotificationPreference.user_id == user.user_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).all()
    stored = {r.event_type: r for r in rows}

    # Return every known event_type, folding in stored overrides.
    prefs = []
    for event in NOTIFICATION_EVENT_TYPES:
        row = stored.get(event)
        prefs.append(
            NotificationPreferenceDTO(
                event_type=event,  # type: ignore[arg-type]
                in_app=row.in_app_enabled if row is not None else True,
                email=row.email_enabled if row is not None else False,
            )
        )
    return NotificationPreferencesResponse(preferences=prefs)


@router.patch("/preferences", response_model=NotificationPreferencesResponse)
async def update_preferences(
    payload: NotificationPreferencesUpdate,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> NotificationPreferencesResponse:
    existing = {
        r.event_type: r
        for r in (
            await session.scalars(
                select(NotificationPreference)
                .where(NotificationPreference.user_id == user.user_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).all()
    }

    for pref in payload.preferences:
        row = existing.get(pref.event_type)
        if row is None:
            session.add(
                NotificationPreference(
                    user_id=user.user_id,
                    event_type=pref.event_type,
                    in_app_enabled=pref.in_app,
                    email_enabled=pref.email,
                )
            )
        else:
            row.in_app_enabled = pref.in_app
            row.email_enabled = pref.email

    await session.flush()
    return await get_preferences(user, session)


# ---- Realtime SSE stream ---------------------------------------------------


def _event_payload(event: NotificationEvent) -> dict[str, Any]:
    """Match `NotificationNewPayload` in `frontend/lib/socket/events.ts`."""
    return {
        "notification": {
            "id": str(event.notification_id),
            "type": event.type,
            "title": event.title,
            "body": event.body,
            "createdAt": event.created_at.isoformat(),
            "read": False,
        }
    }


async def _subscribe(
    bus: NotificationBus,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
) -> tuple[asyncio.Queue[NotificationEvent], Callable[[], None]]:
    """Return a queue of visible events + an unsubscribe fn.

    Visibility filter: broadcast (`user_id=None`) OR addressed-to-me. Applied
    inside the forward callback so subscribers never see events not meant for them.
    """

    queue: asyncio.Queue[NotificationEvent] = asyncio.Queue(maxsize=64)

    async def _forward(event: NotificationEvent) -> None:
        if event.user_id is not None and event.user_id != user_id:
            return
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
            queue.put_nowait(event)

    if isinstance(bus, InMemoryNotificationBus):
        unsub = bus.subscribe(company_id, _forward)
        return queue, unsub

    stop = asyncio.Event()

    async def _pump() -> None:
        async for raw in bus.subscribe(company_id, stop=stop):  # type: ignore[attr-defined]
            raw_user = raw.get("user_id")
            event = NotificationEvent(
                company_id=uuid.UUID(str(raw["company_id"])),
                notification_id=uuid.UUID(str(raw["notification_id"])),
                user_id=uuid.UUID(str(raw_user)) if raw_user else None,
                type=str(raw.get("type", "system")),
                title=str(raw.get("title", "")),
                body=str(raw.get("body", "")),
                payload=raw.get("payload") or {},
            )
            await _forward(event)

    pump_task = asyncio.create_task(_pump())

    def _unsub() -> None:
        stop.set()
        pump_task.cancel()

    return queue, _unsub


async def _sse_iterator(
    request: Request,
    bus: NotificationBus,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
) -> AsyncIterator[bytes]:
    """Emit SSE frames for notification events visible to this user."""

    queue, unsubscribe = await _subscribe(bus, company_id, user_id)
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
            payload = orjson.dumps(_event_payload(event))
            yield b"event: notification:new\ndata: " + payload + b"\n\n"
    finally:
        unsubscribe()


@router.get("/stream")
async def stream_notifications(
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> StreamingResponse:
    """SSE stream of live notifications for the current user + tenant."""

    bus = get_notification_bus()
    return StreamingResponse(
        _sse_iterator(request, bus, user.company_id, user.user_id),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


# Silence unused-import warnings for `datetime` on the path where the stream is
# not exercised (datetime is used by the schemas module).
_ = datetime, UTC


__all__ = ["router"]
