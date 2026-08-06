"""persist_inbound — upsert conversation + insert message row + attachments.

Runs under the per-conversation Redis lock (see `ConversationLocker`) so concurrent
consumers can't race each other on ordering or dedupe. On repeat `wamid` we short-
circuit with `dedup_hit=True` and skip the rest of the graph.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import NotificationBus
from utl_shared.models import Conversation, Message, MessageAttachment
from utl_shared.models.enums import (
    ConversationStatus,
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
)
from utl_shared.notifications import notify

from app.graph.context import PipelineContext
from app.schemas import InboundMessageEnvelope, parse_meta_timestamp


async def persist_inbound(
    ctx: PipelineContext,
    *,
    session: AsyncSession,
    notification_bus: NotificationBus | None = None,
) -> PipelineContext:
    envelope = ctx.envelope

    # 1) Dedupe: a repeated wamid is a Meta retry (or double-fanout). Short-circuit and
    #    let the caller ack the AMQP message without republishing downstream.
    existing_message = (
        await session.scalars(
            select(Message)
            .where(Message.wamid == envelope.message.wamid)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing_message is not None:
        return ctx.model_copy(
            update={
                "conversation_id": existing_message.conversation_id,
                "message_id": existing_message.id,
                "dedup_hit": True,
            }
        )

    # 2) Upsert conversation.
    conversation = await _get_or_create_conversation(session, envelope)

    # 3) Insert message.
    content_type = _map_content_type(envelope.message.type)
    message_ts = parse_meta_timestamp(envelope.message.timestamp)
    message = Message(
        company_id=envelope.company_id,
        conversation_id=conversation.id,
        wamid=envelope.message.wamid,
        direction=MessageDirection.INBOUND,
        sender_type=MessageSenderType.CUSTOMER,
        content_type=content_type,
        text=envelope.message.text,
        payload=_build_payload(envelope, message_ts),
        status=MessageStatus.RECEIVED,
        sent_at=message_ts,
    )
    session.add(message)
    await session.flush()

    # 4) Attachments (if any).
    if envelope.message.media is not None:
        session.add(
            MessageAttachment(
                message_id=message.id,
                kind=envelope.message.type,
                object_key=envelope.message.media.object_key,
                external_id=envelope.message.media.id,
                mime_type=envelope.message.media.mime_type,
                sha256=envelope.message.media.sha256,
            )
        )

    # 5) Bump conversation activity + naming.
    conversation.last_message_at = message_ts
    if envelope.conversation_key.contact_name and not conversation.contact_name:
        conversation.contact_name = envelope.conversation_key.contact_name

    # 6) Notify: only when a human is (or should be) driving the conversation.
    # Bot-handled turns would spam agents, so gate on non-BOT status.
    if conversation.status in (ConversationStatus.HANDOFF_PENDING, ConversationStatus.HUMAN):
        await notify(
            session,
            company_id=envelope.company_id,
            user_id=conversation.assigned_agent_id,
            type="new_message",
            title="New customer message",
            body=(envelope.message.text or "").strip()[:280],
            payload={
                "conversation_id": str(conversation.id),
                "message_id": str(message.id),
                "wamid": envelope.message.wamid,
                "contact_wa_id": envelope.conversation_key.wa_id,
            },
            bus=notification_bus,
        )

    return ctx.model_copy(
        update={
            "conversation_id": conversation.id,
            "message_id": message.id,
            "dedup_hit": False,
        }
    )


async def _get_or_create_conversation(
    session: AsyncSession, envelope: InboundMessageEnvelope
) -> Conversation:
    stmt = (
        select(Conversation)
        .where(
            Conversation.company_id == envelope.company_id,
            Conversation.whatsapp_account_id == envelope.whatsapp_account_id,
            Conversation.contact_wa_id == envelope.conversation_key.wa_id,
            Conversation.status != ConversationStatus.CLOSED,
        )
        .execution_options(skip_tenant_filter=True)
    )
    existing = (await session.scalars(stmt)).one_or_none()
    if existing is not None:
        return existing

    conv = Conversation(
        company_id=envelope.company_id,
        whatsapp_account_id=envelope.whatsapp_account_id,
        contact_wa_id=envelope.conversation_key.wa_id,
        contact_name=envelope.conversation_key.contact_name,
        status=ConversationStatus.BOT,
        last_message_at=datetime.now(UTC),
    )
    session.add(conv)
    await session.flush()
    return conv


def _map_content_type(raw: str) -> MessageContentType:
    try:
        return MessageContentType(raw)
    except ValueError:
        return MessageContentType.UNKNOWN


def _build_payload(envelope: InboundMessageEnvelope, ts: datetime) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "meta_timestamp": ts.isoformat(),
        "event_id": envelope.event_id,
    }
    if envelope.message.context:
        payload["context"] = envelope.message.context
    if envelope.raw is not None:
        payload["raw"] = envelope.raw
    return payload


__all__ = ["persist_inbound"]
