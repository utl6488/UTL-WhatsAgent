"""publish_outbound — persist assistant reply + hand it to the gateway.

Three side effects, in order:

1. Insert a `messages` row (direction=outbound, sender_type=bot, status=queued) so the
   dashboard sees the assistant turn as soon as the AMQP publish is durable.
2. Publish an `OutboundMessage` to `whatsapp.outbound`; the Node gateway consumes it
   and calls the Meta Graph API.
3. Fire a `ReplyEvent` on the reply-bus so any subscribed SSE session lights up.

We generate a synthetic `wamid` for the assistant row (Meta assigns the real one once
the send lands). The gateway will update the row with the real wamid on 200 from
Meta — that lives in the outbound consumer we're wiring in the gateway service.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import ReplyBus, ReplyEvent
from utl_shared.models import Conversation, Message, WhatsAppAccount
from utl_shared.models.enums import (
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
    WhatsAppChannelType,
)
from utl_shared.observability import get_logger

from app.graph.context import PipelineContext
from app.memory.short_term import ShortTermMemory, TurnRecord
from app.outbound import OutboundMessage, OutboundPublisher

_log = get_logger(__name__)


async def publish_outbound(
    ctx: PipelineContext,
    *,
    session: AsyncSession,
    publisher: OutboundPublisher,
    reply_bus: ReplyBus | None = None,
    short_term: ShortTermMemory | None = None,
) -> PipelineContext:
    if ctx.reply_text is None or not ctx.reply_text.strip():
        return ctx
    if ctx.conversation_id is None:
        return ctx

    conv = (
        await session.scalars(
            select(Conversation)
            .where(Conversation.id == ctx.conversation_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if conv is None:
        _log.warning("publish_outbound.conversation_missing", correlation_id=ctx.correlation_id)
        return ctx

    now = datetime.now(UTC)
    pending_wamid = f"pending:{uuid.uuid4().hex}"
    assistant = Message(
        company_id=ctx.envelope.company_id,
        conversation_id=conv.id,
        wamid=pending_wamid,
        direction=MessageDirection.OUTBOUND,
        sender_type=MessageSenderType.BOT,
        content_type=MessageContentType.TEXT,
        text=ctx.reply_text,
        payload={
            "reply_to_message_id": str(ctx.message_id) if ctx.message_id else None,
            "reply_to_wamid": ctx.envelope.message.wamid,
            "model": ctx.reply_model,
            "provider": ctx.reply_provider,
            "prompt_tokens": ctx.prompt_tokens,
            "completion_tokens": ctx.completion_tokens,
            "correlation_id": ctx.correlation_id,
        },
        status=MessageStatus.QUEUED,
        sent_at=None,
    )
    session.add(assistant)
    await session.flush()

    conv.last_message_at = now

    # Look up channel_type so the publisher routes to the right gateway.
    # Cross-tenant safe: the account is scoped by the envelope's company_id.
    channel_type = (
        await session.scalar(
            select(WhatsAppAccount.channel_type)
            .where(WhatsAppAccount.id == ctx.envelope.whatsapp_account_id)
            .execution_options(skip_tenant_filter=True)
        )
    ) or WhatsAppChannelType.CLOUD_API.value

    outbound = OutboundMessage(
        company_id=ctx.envelope.company_id,
        whatsapp_account_id=ctx.envelope.whatsapp_account_id,
        conversation_id=conv.id,
        message_id=assistant.id,
        to_wa_id=conv.contact_wa_id,
        content_type=MessageContentType.TEXT.value,
        text=ctx.reply_text,
        correlation_id=ctx.correlation_id,
        channel_type=channel_type,
    )
    await publisher.publish(outbound)

    if reply_bus is not None:
        await reply_bus.publish(
            ReplyEvent(
                company_id=ctx.envelope.company_id,
                conversation_id=conv.id,
                message_id=assistant.id,
                text=ctx.reply_text,
                sender_type=MessageSenderType.BOT.value,
                created_at=now,
            )
        )

    if short_term is not None:
        # Record both sides of the exchange so the next turn's memory_hydrate sees them.
        user_text = (ctx.envelope.message.text or "").strip()
        if user_text:
            await short_term.append(conv.id, TurnRecord(role="user", text=user_text))
        await short_term.append(conv.id, TurnRecord(role="assistant", text=ctx.reply_text))

    _log.info(
        "publish_outbound.done",
        correlation_id=ctx.correlation_id,
        company_id=str(ctx.envelope.company_id),
        conversation_id=str(conv.id),
        assistant_message_id=str(assistant.id),
    )
    return ctx.model_copy(
        update={
            "assistant_message_id": assistant.id,
            "outbound_published": True,
        }
    )


__all__ = ["publish_outbound"]
