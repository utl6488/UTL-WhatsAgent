"""human_handoff — trigger handoff when confidence drops below the tenant's threshold.

Runs after `confidence`. If the score is at or below the tenant's threshold AND
handoff is enabled AND at least one agent is online, we:

1. Flip `conversations.status` to `handoff_pending`.
2. Assign an agent via the round-robin assigner (best-effort — no online agents leaves
   `assigned_agent_id` NULL for a supervisor to pick up).
3. Overwrite `ctx.reply_text` with the tenant's `handoff_reply` so the customer gets a
   polite "we're connecting you" message instead of the low-confidence bot text.
4. Emit a `handoff` ConversationEvent on the reply bus so the dashboard lights up.

If handoff is disabled the low-confidence signal is still recorded on the ctx (for
analytics) but the bot's reply proceeds normally.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import ConversationEvent, NotificationBus, ReplyBus
from utl_shared.models import Conversation
from utl_shared.models.enums import ConversationStatus
from utl_shared.notifications import notify
from utl_shared.observability import get_logger

from app.ai import get_or_create_default_ai_config
from app.graph.context import PipelineContext
from app.handoff import AgentPresence, NoAgentAvailableError, RoundRobinAssigner

_log = get_logger(__name__)


async def human_handoff(
    ctx: PipelineContext,
    *,
    session: AsyncSession,
    presence: AgentPresence,
    assigner: RoundRobinAssigner,
    reply_bus: ReplyBus | None = None,
    notification_bus: NotificationBus | None = None,
) -> PipelineContext:
    if ctx.cache_hit or ctx.conversation_id is None or ctx.confidence_score is None:
        return ctx

    config = await get_or_create_default_ai_config(session, ctx.envelope.company_id)
    if not config.handoff_enabled:
        return ctx
    if ctx.confidence_score > config.confidence_threshold:
        return ctx

    conv = (
        await session.scalars(
            select(Conversation)
            .where(Conversation.id == ctx.conversation_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if conv is None:
        return ctx
    # A conversation already claimed by a human should not be re-assigned.
    if conv.status == ConversationStatus.HUMAN:
        return ctx

    conv.status = ConversationStatus.HANDOFF_PENDING

    assigned: uuid.UUID | None = None
    online = await presence.active(ctx.envelope.company_id)
    if online:
        try:
            assigned = await assigner.assign(ctx.envelope.company_id, online)
            conv.assigned_agent_id = assigned
        except NoAgentAvailableError:
            assigned = None

    # Replace the bot reply with the tenant's polite handoff message.
    handoff_text = config.handoff_reply

    if reply_bus is not None:
        await reply_bus.publish(
            ConversationEvent(
                company_id=ctx.envelope.company_id,
                conversation_id=conv.id,
                type="handoff",
                sender_type="system",
                assigned_agent_id=assigned,
                status=ConversationStatus.HANDOFF_PENDING.value,
                confidence_score=ctx.confidence_score,
                text=handoff_text,
                payload={
                    "reason": "confidence_below_threshold",
                    "threshold": config.confidence_threshold,
                },
            )
        )

    # Tray notification: address the assigned agent directly if we picked one,
    # otherwise broadcast so any supervisor can pick it up.
    await notify(
        session,
        company_id=ctx.envelope.company_id,
        user_id=assigned,
        type="handoff",
        title="Conversation needs a human",
        body=(
            f"Bot confidence dropped to {ctx.confidence_score:.2f}; "
            "conversation flipped to handoff_pending."
        ),
        payload={
            "conversation_id": str(conv.id),
            "assigned_agent_id": str(assigned) if assigned else None,
            "confidence_score": ctx.confidence_score,
            "reason": "confidence_below_threshold",
        },
        bus=notification_bus,
    )

    _log.info(
        "handoff.triggered",
        correlation_id=ctx.correlation_id,
        conversation_id=str(conv.id),
        assigned_agent_id=str(assigned) if assigned else None,
        confidence_score=ctx.confidence_score,
    )

    return ctx.model_copy(
        update={
            "handoff_triggered": True,
            "handoff_assigned_agent_id": assigned,
            "reply_text": handoff_text,
            "reply_model": "system/handoff",
            "reply_provider": "system",
        }
    )


__all__ = ["human_handoff"]
