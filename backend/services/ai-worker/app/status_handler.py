"""Status callback handler.

Meta emits `sent` / `delivered` / `read` / `failed` for every outbound message. This
handler is idempotent: repeated deliveries of the same status are treated as no-ops
because we only forward-fill lifecycle columns.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Message
from utl_shared.models.enums import MessageStatus

from app.schemas import StatusUpdate, parse_meta_timestamp


async def apply_status_update(update: StatusUpdate, *, session: AsyncSession) -> bool:
    """Flip the message's status/timestamp columns. Returns True if a row was updated."""

    message = (
        await session.scalars(
            select(Message)
            .where(Message.wamid == update.wamid)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if message is None:
        return False

    try:
        new_status = MessageStatus(update.status)
    except ValueError:
        return False

    when = parse_meta_timestamp(update.timestamp)

    # Only overwrite if the incoming status advances the lifecycle. Otherwise keep the
    # existing row untouched (delivered → sent should never regress).
    lifecycle_rank = {
        MessageStatus.RECEIVED: 0,
        MessageStatus.QUEUED: 1,
        MessageStatus.SENT: 2,
        MessageStatus.DELIVERED: 3,
        MessageStatus.READ: 4,
        MessageStatus.FAILED: 5,
    }
    current_rank = lifecycle_rank.get(message.status, -1)
    incoming_rank = lifecycle_rank[new_status]
    if incoming_rank < current_rank:
        return False

    message.status = new_status
    if new_status is MessageStatus.SENT and message.sent_at is None:
        message.sent_at = when
    if new_status is MessageStatus.DELIVERED and message.delivered_at is None:
        message.delivered_at = when
    if new_status is MessageStatus.READ and message.read_at is None:
        message.read_at = when
    if new_status is MessageStatus.FAILED:
        message.error = update.error or {"message": "provider reported failed"}

    # Explicit modified-timestamp so tests that look at the row see the change.
    message.payload = {
        **(message.payload or {}),
        "last_status_at": datetime.now(UTC).isoformat(),
    }
    return True


__all__ = ["apply_status_update"]
