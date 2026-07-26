"""Consumer for `whatsapp.status`.

Deserialize the canonical StatusUpdate JSON, run `apply_status_update`, commit. Same
ack-on-success / nack-on-failure semantics as the inbound consumer.
"""

from __future__ import annotations

import orjson
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.observability import get_logger

from app.schemas import StatusUpdate
from app.status_handler import apply_status_update

_log = get_logger(__name__)


class InvalidStatusUpdateError(Exception):
    """Body did not deserialize into a `StatusUpdate`."""


class StatusConsumer:
    def __init__(self, *, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def handle(self, body: bytes, correlation_id: str) -> bool:
        update = _parse_status(body)
        async with self._session_factory() as session:
            try:
                updated = await apply_status_update(update, session=session)
                await session.commit()
            except Exception:
                await session.rollback()
                raise
        _log.info(
            "status.processed",
            correlation_id=correlation_id,
            event_id=update.event_id,
            wamid=update.wamid,
            status=update.status,
            matched=updated,
        )
        return updated


def _parse_status(body: bytes) -> StatusUpdate:
    try:
        data = orjson.loads(body)
    except orjson.JSONDecodeError as exc:
        raise InvalidStatusUpdateError(f"body is not valid JSON: {exc}") from exc
    try:
        return StatusUpdate.model_validate(data)
    except ValidationError as exc:
        raise InvalidStatusUpdateError(f"status update failed validation: {exc}") from exc


__all__ = ["InvalidStatusUpdateError", "StatusConsumer"]
