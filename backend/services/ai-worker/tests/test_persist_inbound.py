"""persist_inbound node: fresh insert, dedupe on wamid, media attachment."""

from __future__ import annotations

from typing import Any

import orjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.consumers.inbound_consumer import InboundConsumer
from app.locks import ConversationLocker
from utl_shared.models import Conversation, Message, MessageAttachment


async def test_first_message_creates_conversation_and_row(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope()

    result = await consumer.handle(orjson.dumps(envelope), "corr-1")

    assert result.dedup_hit is False
    assert result.conversation_id is not None
    assert result.message_id is not None

    async with session_factory() as session:
        conv = await session.get(Conversation, result.conversation_id)
        msg = await session.get(Message, result.message_id)
    assert conv is not None
    assert conv.contact_wa_id == "15555550100"
    assert conv.contact_name == "Alice"
    assert conv.last_message_at is not None
    assert msg is not None
    assert msg.wamid == envelope["message"]["wamid"]
    assert msg.text == "hi"
    assert msg.direction.value == "inbound"
    assert msg.sender_type.value == "customer"
    assert msg.status.value == "received"


async def test_repeated_wamid_is_deduped(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(wamid="wamid.dup")

    first = await consumer.handle(orjson.dumps(envelope), "corr-A")
    assert first.dedup_hit is False

    second = await consumer.handle(orjson.dumps(envelope), "corr-B")
    assert second.dedup_hit is True
    assert second.message_id == first.message_id
    assert second.conversation_id == first.conversation_id

    async with session_factory() as session:
        rows = (await session.scalars(select(Message))).all()
    assert len(rows) == 1


async def test_media_message_creates_attachment(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    envelope = build_inbound_envelope(content_type="image", text="")
    envelope["message"]["media"] = {
        "id": "media-1",
        "mime_type": "image/jpeg",
        "sha256": "abc",
    }

    result = await consumer.handle(orjson.dumps(envelope), "corr-media")
    assert result.message_id is not None

    async with session_factory() as session:
        attachments = (await session.scalars(select(MessageAttachment))).all()
    assert len(attachments) == 1
    assert attachments[0].kind == "image"
    assert attachments[0].mime_type == "image/jpeg"
    assert attachments[0].external_id == "media-1"


async def test_two_customers_get_separate_conversations(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)

    await consumer.handle(
        orjson.dumps(build_inbound_envelope(wamid="w1", wa_id="1500")), "corr-1"
    )
    await consumer.handle(
        orjson.dumps(build_inbound_envelope(wamid="w2", wa_id="1600")), "corr-2"
    )

    async with session_factory() as session:
        rows = (await session.scalars(select(Conversation))).all()
    assert len(rows) == 2
    assert {c.contact_wa_id for c in rows} == {"1500", "1600"}
