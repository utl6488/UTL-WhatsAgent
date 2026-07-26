"""StatusConsumer flips messages.status forward through the lifecycle."""

from __future__ import annotations

from typing import Any

import orjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.consumers.inbound_consumer import InboundConsumer
from app.consumers.status_consumer import StatusConsumer
from app.locks import ConversationLocker
from utl_shared.models import Message


async def _seed_message(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    wamid: str,
) -> None:
    consumer = InboundConsumer(session_factory=session_factory, locker=locker)
    await consumer.handle(orjson.dumps(build_inbound_envelope(wamid=wamid)), "corr")


async def test_status_delivered_flips_row(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    build_status_update: Any,
) -> None:
    await _seed_message(session_factory, locker, build_inbound_envelope, "wamid.deliver")
    consumer = StatusConsumer(session_factory=session_factory)

    updated = await consumer.handle(
        orjson.dumps(build_status_update(wamid="wamid.deliver", status="delivered")),
        "corr-2",
    )
    assert updated is True

    async with session_factory() as session:
        msg = (
            await session.scalars(select(Message).where(Message.wamid == "wamid.deliver"))
        ).one()
    assert msg.status.value == "delivered"
    assert msg.delivered_at is not None


async def test_status_read_updates_read_at(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    build_status_update: Any,
) -> None:
    await _seed_message(session_factory, locker, build_inbound_envelope, "wamid.read")
    consumer = StatusConsumer(session_factory=session_factory)

    await consumer.handle(
        orjson.dumps(build_status_update(wamid="wamid.read", status="delivered")), "c1"
    )
    await consumer.handle(
        orjson.dumps(build_status_update(wamid="wamid.read", status="read")), "c2"
    )

    async with session_factory() as session:
        msg = (
            await session.scalars(select(Message).where(Message.wamid == "wamid.read"))
        ).one()
    assert msg.status.value == "read"
    assert msg.read_at is not None
    assert msg.delivered_at is not None  # earlier status still persisted


async def test_status_regression_ignored(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    build_status_update: Any,
) -> None:
    await _seed_message(session_factory, locker, build_inbound_envelope, "wamid.reg")
    consumer = StatusConsumer(session_factory=session_factory)

    await consumer.handle(
        orjson.dumps(build_status_update(wamid="wamid.reg", status="delivered")), "c1"
    )
    # A stale earlier status arrives afterwards → must not roll the row backwards.
    ignored = await consumer.handle(
        orjson.dumps(build_status_update(wamid="wamid.reg", status="sent")), "c2"
    )
    assert ignored is False

    async with session_factory() as session:
        msg = (
            await session.scalars(select(Message).where(Message.wamid == "wamid.reg"))
        ).one()
    assert msg.status.value == "delivered"


async def test_status_for_unknown_wamid_is_noop(
    session_factory: async_sessionmaker,
    build_status_update: Any,
) -> None:
    consumer = StatusConsumer(session_factory=session_factory)
    updated = await consumer.handle(
        orjson.dumps(build_status_update(wamid="wamid.nowhere", status="delivered")),
        "c",
    )
    assert updated is False


async def test_status_failed_records_error(
    session_factory: async_sessionmaker,
    locker: ConversationLocker,
    build_inbound_envelope: Any,
    build_status_update: Any,
) -> None:
    await _seed_message(session_factory, locker, build_inbound_envelope, "wamid.fail")
    consumer = StatusConsumer(session_factory=session_factory)

    payload = build_status_update(wamid="wamid.fail", status="failed")
    payload["error"] = {"code": 131047, "title": "Re-engagement message"}

    await consumer.handle(orjson.dumps(payload), "c")
    async with session_factory() as session:
        msg = (
            await session.scalars(select(Message).where(Message.wamid == "wamid.fail"))
        ).one()
    assert msg.status.value == "failed"
    assert msg.error == {"code": 131047, "title": "Re-engagement message"}
