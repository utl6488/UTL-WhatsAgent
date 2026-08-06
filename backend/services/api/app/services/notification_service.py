"""notify() — thin wrapper around the shared helper that injects the app-level bus.

Producer sites in this service call this one-liner. The shared helper does the
DB insert + bus publish; this file only exists to bind the process-wide
`get_notification_bus()` bus so callers don't need to import the realtime
package themselves.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Notification
from utl_shared.notifications import notify as _notify_shared

from app.realtime import get_notification_bus


async def notify(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID | None,
    type: str,
    title: str,
    body: str = "",
    payload: dict[str, Any] | None = None,
) -> Notification:
    return await _notify_shared(
        session,
        company_id=company_id,
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        payload=payload,
        bus=get_notification_bus(),
    )


__all__ = ["notify"]
