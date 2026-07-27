"""Phase-8 SSE stub: `GET /conversations/{id}/stream` opens an event-stream response.

The cross-thread publish → consume path is exercised at the pure-bus level
(`test_reply_bus_fanout`) — TestClient's synchronous transport makes verifying live
SSE fanout inside FastAPI unreliable, and the real Redis subscribe path lands in
Phase 11 alongside the operator-console realtime story.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from utl_shared.messaging import InMemoryReplyBus, ReplyEvent

from app.realtime import get_reply_bus, reset_reply_bus, set_reply_bus
from utl_shared.models import WhatsAppAccount


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _isolate_reply_bus() -> Any:
    reset_reply_bus()
    set_reply_bus(InMemoryReplyBus())
    yield
    reset_reply_bus()


async def _seed_conv(session_factory: Any, company_id: uuid.UUID) -> uuid.UUID:
    from utl_shared.models import Conversation

    async with session_factory() as session:
        account = WhatsAppAccount(
            company_id=company_id,
            phone_number_id="PHONE_STREAM",
            waba_id="WABA_A",
            display_phone="+15551230000",
            access_token_encrypted="ct",
            webhook_verify_token="vt",
        )
        session.add(account)
        await session.flush()
        conv = Conversation(
            company_id=company_id,
            whatsapp_account_id=account.id,
            contact_wa_id="15555550100",
            contact_name="Alice",
        )
        session.add(conv)
        await session.commit()
        return conv.id


async def test_sse_stream_route_exists_on_openapi(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    """Cheap wiring check that doesn't hold an SSE socket open in the sync test client.

    TestClient's synchronous transport keeps the connection open until the streaming
    generator returns, so actually consuming the SSE body inside pytest is fragile —
    the real subscribe/publish path is covered by `test_reply_bus_fanout` below and by
    the Phase-11 realtime suite that runs against a live event loop.
    """

    schema = client.get("/openapi.json").json()
    paths = schema.get("paths", {})
    assert "/api/v1/conversations/{conversation_id}/stream" in paths


async def test_sse_stream_404_for_unknown_conversation(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get(f"/api/v1/conversations/{uuid.uuid4()}/stream", headers=_hdr(token))
    assert resp.status_code == 404


async def test_sse_stream_requires_auth(client: TestClient) -> None:
    resp = client.get(f"/api/v1/conversations/{uuid.uuid4()}/stream")
    assert resp.status_code in (401, 403)


async def test_reply_bus_fanout_only_targets_matching_subscribers() -> None:
    """Pure unit test of the InMemoryReplyBus — proves subscribers see their events."""

    bus = InMemoryReplyBus()
    company_a = uuid.uuid4()
    company_b = uuid.uuid4()
    seen_a: list[ReplyEvent] = []
    seen_b: list[ReplyEvent] = []

    async def on_a(event: ReplyEvent) -> None:
        seen_a.append(event)

    async def on_b(event: ReplyEvent) -> None:
        seen_b.append(event)

    unsub_a = bus.subscribe(company_a, on_a)
    bus.subscribe(company_b, on_b)

    await bus.publish(
        ReplyEvent(
            company_id=company_a,
            conversation_id=uuid.uuid4(),
            message_id=uuid.uuid4(),
            text="hi",
        )
    )
    assert len(seen_a) == 1
    assert seen_b == []

    unsub_a()
    await bus.publish(
        ReplyEvent(
            company_id=company_a,
            conversation_id=uuid.uuid4(),
            message_id=uuid.uuid4(),
            text="after-unsub",
        )
    )
    assert len(seen_a) == 1  # unsubscribed → no delivery


async def test_reply_bus_get_returns_singleton() -> None:
    """Same call returns the same instance so publishers and SSE share state."""

    reset_reply_bus()
    a = get_reply_bus()
    b = get_reply_bus()
    assert a is b


async def test_reply_bus_event_serializes_expected_json_shape() -> None:
    ev = ReplyEvent(
        company_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        conversation_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        message_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        text="ok",
    )
    import orjson

    parsed = orjson.loads(ev.to_json())
    assert parsed["company_id"] == str(ev.company_id)
    assert parsed["conversation_id"] == str(ev.conversation_id)
    assert parsed["message_id"] == str(ev.message_id)
    assert parsed["text"] == "ok"
    assert "created_at" in parsed


# Silence unused-import warning; asyncio is here for signature parity with future tests.
_ = asyncio
