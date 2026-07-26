"""Fixtures for ai-worker tests.

We use aiosqlite for the DB and a tiny in-memory Redis stub for the conversation lock,
so the whole suite runs without Docker.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.locks import ConversationLocker
from utl_shared.models import (
    Base,
    BillingPlan,
    Company,
    WhatsAppAccount,
)
from utl_shared.models.enums import CompanyStatus


class FakeRedis:
    """Minimal SET NX PX + eval implementation used by ConversationLocker."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float]] = {}

    async def set(
        self,
        name: str,
        value: str,
        nx: bool = False,
        px: int | None = None,
    ) -> bool | None:
        now = asyncio.get_event_loop().time() * 1000
        existing = self._store.get(name)
        if existing is not None and existing[1] > now:
            if nx:
                return None
        expiry = now + (px if px is not None else 30_000)
        self._store[name] = (value, expiry)
        return True

    async def eval(self, script: str, numkeys: int, *keys_and_args: str) -> object:
        # The script we run just deletes the key iff the value matches. Emulate directly.
        key = keys_and_args[0]
        expected = keys_and_args[1]
        current = self._store.get(key)
        if current is not None and current[0] == expected:
            del self._store[key]
            return 1
        return 0


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture
async def seeded_account(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, Any]:
    """Seed a company + one WABA phone we can reference in envelopes."""

    plan = BillingPlan(code="free", name="Free", price_usd_month=0)
    company = Company(slug="acme", name="Acme", status=CompanyStatus.ACTIVE)

    async with session_factory() as session:
        session.add_all([plan, company])
        await session.flush()
        account = WhatsAppAccount(
            company_id=company.id,
            phone_number_id="PHONE_A",
            waba_id="WABA_A",
            display_phone="+15551230000",
            access_token_encrypted="ct",
            webhook_verify_token="vt",
        )
        session.add(account)
        await session.commit()

    return {
        "company_id": company.id,
        "whatsapp_account_id": account.id,
    }


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
def locker(fake_redis: FakeRedis) -> ConversationLocker:
    return ConversationLocker(fake_redis, ttl_seconds=5, wait_ms=25, max_wait_ms=500)


InboundBuilder = Callable[..., dict[str, Any]]


@pytest.fixture
def build_inbound_envelope(seeded_account: dict[str, Any]) -> InboundBuilder:
    def _make(
        *,
        wamid: str = "wamid.test1",
        wa_id: str = "15555550100",
        text: str = "hi",
        contact_name: str | None = "Alice",
        content_type: str = "text",
        timestamp: str = "1721770000",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        message: dict[str, Any] = {
            "wamid": wamid,
            "type": content_type,
            "timestamp": timestamp,
        }
        if content_type == "text":
            message["text"] = text
        envelope: dict[str, Any] = {
            "schema_version": "1.0.0",
            "event_id": event_id or f"evt-{uuid.uuid4()}",
            "company_id": str(seeded_account["company_id"]),
            "whatsapp_account_id": str(seeded_account["whatsapp_account_id"]),
            "conversation_key": {"wa_id": wa_id, "contact_name": contact_name},
            "message": message,
        }
        return envelope

    return _make


@pytest.fixture
def build_status_update(seeded_account: dict[str, Any]) -> Callable[..., dict[str, Any]]:
    def _make(
        *,
        wamid: str,
        status: str = "delivered",
        timestamp: str = "1721770010",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "event_id": event_id or f"stat-{uuid.uuid4()}",
            "company_id": str(seeded_account["company_id"]),
            "whatsapp_account_id": str(seeded_account["whatsapp_account_id"]),
            "wamid": wamid,
            "status": status,
            "timestamp": timestamp,
        }

    return _make


NoopAwait = Callable[[Any], Awaitable[Any]]
