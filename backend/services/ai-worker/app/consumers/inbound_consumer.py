"""Consumer for `whatsapp.inbound.ai`.

Runs the (Phase-6-minimal) graph under a per-conversation Redis lock and commits the
DB txn on success. On failure the AMQP message is nacked → DLX; the exception is
re-raised so upstream telemetry sees it.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

import orjson
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.observability import get_logger

from app.graph.context import PipelineContext
from app.graph.nodes import persist_inbound
from app.locks import ConversationLocker, ConversationLockError
from app.schemas import InboundMessageEnvelope

_log = get_logger(__name__)


class InvalidInboundMessageError(Exception):
    """Body did not deserialize into an `InboundMessageEnvelope`."""


PipelineRunner = Callable[[PipelineContext, AsyncSession], Awaitable[PipelineContext]]


async def _default_pipeline(ctx: PipelineContext, session: AsyncSession) -> PipelineContext:
    return await persist_inbound(ctx, session=session)


class InboundConsumer:
    """Encapsulates the per-message processing pipeline.

    Structured this way (no AMQP dependency in the class itself) so tests can drive it
    with a raw JSON payload without spinning up RabbitMQ. The real AMQP consumer loop
    (in `entrypoint.py`) hands us bytes + correlation id and expects a Bool result:
    True = ack, False = nack + retry.
    """

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        locker: ConversationLocker,
        pipeline: PipelineRunner = _default_pipeline,
    ) -> None:
        self._session_factory = session_factory
        self._locker = locker
        self._pipeline = pipeline

    async def handle(self, body: bytes, correlation_id: str) -> PipelineContext:
        envelope = _parse_envelope(body)
        # We don't know the conversation_id until persist_inbound resolves it, so the
        # ordering lock is keyed on the (whatsapp_account_id, wa_id) pair — same
        # deterministic mapping the conversation upsert uses.
        conv_key = _stable_lock_id(envelope.whatsapp_account_id, envelope.conversation_key.wa_id)
        try:
            async with self._locker.lock(conv_key), self._session_factory() as session:
                ctx = PipelineContext(correlation_id=correlation_id, envelope=envelope)
                try:
                    result = await self._pipeline(ctx, session)
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise
            _log.info(
                "inbound.processed",
                correlation_id=correlation_id,
                event_id=envelope.event_id,
                wamid=envelope.message.wamid,
                dedup_hit=result.dedup_hit,
            )
            return result
        except ConversationLockError:
            _log.warning(
                "inbound.lock_wait_exceeded",
                correlation_id=correlation_id,
                conversation_lock_id=str(conv_key),
            )
            raise


def _parse_envelope(body: bytes) -> InboundMessageEnvelope:
    try:
        data = orjson.loads(body)
    except orjson.JSONDecodeError as exc:
        raise InvalidInboundMessageError(f"body is not valid JSON: {exc}") from exc
    try:
        return InboundMessageEnvelope.model_validate(data)
    except ValidationError as exc:
        raise InvalidInboundMessageError(f"envelope failed validation: {exc}") from exc


def _stable_lock_id(whatsapp_account_id: uuid.UUID, wa_id: str) -> uuid.UUID:
    """Deterministic UUID derived from account+contact for the lock keyspace.

    Using a UUID (not a raw string) lets us reuse `ConversationLocker` for both this
    pre-persist stage AND future post-persist stages that key on the real conversation
    row — the string form is `lock:conv:{uuid}` in both cases.
    """

    return uuid.uuid5(whatsapp_account_id, wa_id)


__all__ = ["InboundConsumer", "InvalidInboundMessageError", "PipelineRunner"]
