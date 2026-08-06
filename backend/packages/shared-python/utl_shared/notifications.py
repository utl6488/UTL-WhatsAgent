"""Shared notify() helper for producers in any service.

Both `api` (in-process producers: user invited, prompt published, usage alerts)
and `ai-worker` (cross-service producers: handoff, kb indexed, new message) call
this. The DB row is authoritative — tray polls will pick it up after commit —
and the bus publish is best-effort for live tray push.

`bus=None` skips the publish; the DB row alone is enough for correctness.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from utl_shared.messaging import NotificationBus, NotificationEvent
from utl_shared.models import Notification


async def notify(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID | None,
    type: str,
    title: str,
    body: str = "",
    payload: dict[str, Any] | None = None,
    bus: NotificationBus | None = None,
) -> Notification:
    """Insert a Notification row and (optionally) publish a live event to `bus`."""

    row = Notification(
        company_id=company_id,
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        payload=payload,
    )
    session.add(row)
    await session.flush()

    if bus is not None:
        await bus.publish(
            NotificationEvent(
                company_id=company_id,
                notification_id=row.id,
                user_id=user_id,
                type=type,
                title=title,
                body=body,
                payload=payload or {},
                created_at=row.created_at,
            )
        )
    return row


__all__ = ["notify"]
