"""End-to-end Phase-6 flow.

Push a canonical inbound envelope through `InboundConsumer` (as the AMQP consumer
would); then re-open the same aiosqlite factory and confirm the message + conversation
are readable via a plain SQL `SELECT` — the exact shape the API's `/conversations`
route exposes. This proves "webhook → row visible" within the same process.
"""

from __future__ import annotations

from typing import Any

import orjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.consumers.inbound_consumer import InboundConsumer
from app.consumers.status_consumer import StatusConsumer
from app.locks import ConversationLocker
from utl_shared.models import Conversation, Message


async def test_webhook_body_becomes_conversation_and_message_row(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    envelope = build_inbound_envelope(wamid="wamid.e2e", text="hi from meta")
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)

    result = await consumer.handle(orjson.dumps(envelope), "corr-e2e")

    async with session_factory() as session:
        convs = (
            await session.scalars(select(Conversation).order_by(Conversation.created_at))
        ).all()
        msgs = (
            await session.scalars(select(Message).order_by(Message.created_at))
        ).all()

    assert len(convs) == 1
    assert convs[0].id == result.conversation_id
    assert convs[0].contact_name == "Alice"

    assert len(msgs) == 1
    assert msgs[0].wamid == "wamid.e2e"
    assert msgs[0].text == "hi from meta"
    # `payload` should carry the meta_timestamp + event_id from the envelope.
    assert msgs[0].payload["event_id"] == envelope["event_id"]
    assert "meta_timestamp" in msgs[0].payload


async def test_status_callback_flips_message_status(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    build_status_update: Any,
) -> None:
    """Second half of the E2E: the same wamid is later delivered → status advances."""

    inbound = InboundConsumer(session_factory=session_factory, locker=locker)
    await inbound.handle(orjson.dumps(build_inbound_envelope(wamid="wamid.delivered")), "c")

    status = StatusConsumer(session_factory=session_factory)
    await status.handle(
        orjson.dumps(
            build_status_update(wamid="wamid.delivered", status="delivered")
        ),
        "c",
    )

    async with session_factory() as session:
        msg = (
            await session.scalars(select(Message).where(Message.wamid == "wamid.delivered"))
        ).one()
    assert msg.status.value == "delivered"
    assert msg.delivered_at is not None
