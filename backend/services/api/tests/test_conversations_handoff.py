"""Phase 11 — agent-side handoff endpoints.

Covers:
* POST /conversations/{id}/messages   — agent reply is persisted, published to the
  outbound queue, and fanned out as an `agent_reply` conversation event.
* POST /conversations/{id}/handoff    — with target agent → HUMAN, without → HANDOFF_PENDING.
* POST /conversations/{id}/release    — clears assignment, returns to BOT, or closes.
* POST /conversations/agent/presence  — heartbeat lands in the presence store.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from utl_shared.messaging import ConversationEvent, InMemoryReplyBus
from utl_shared.models import WhatsAppAccount
from utl_shared.models.enums import ConversationStatus

from app.deps.services import get_agent_outbound_publisher, get_presence_store
from app.handoff import InMemoryAgentOutbound, InMemoryPresenceStore
from app.realtime import reset_reply_bus, set_reply_bus


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def bus() -> Any:
    reset_reply_bus()
    b = InMemoryReplyBus()
    set_reply_bus(b)
    yield b
    reset_reply_bus()


@pytest.fixture
def outbound() -> InMemoryAgentOutbound:
    return InMemoryAgentOutbound()


@pytest.fixture
def presence() -> InMemoryPresenceStore:
    return InMemoryPresenceStore()


@pytest.fixture
def wired_app(
    app: FastAPI,
    outbound: InMemoryAgentOutbound,
    presence: InMemoryPresenceStore,
) -> FastAPI:
    app.dependency_overrides[get_agent_outbound_publisher] = lambda: outbound
    app.dependency_overrides[get_presence_store] = lambda: presence
    return app


@pytest.fixture
def wired_client(wired_app: FastAPI) -> TestClient:
    return TestClient(wired_app)


async def _seed_conv(
    session_factory: Any,
    company_id: uuid.UUID,
    *,
    status: ConversationStatus = ConversationStatus.BOT,
    assigned_agent_id: uuid.UUID | None = None,
) -> uuid.UUID:
    from utl_shared.models import Conversation

    async with session_factory() as session:
        account = WhatsAppAccount(
            company_id=company_id,
            phone_number_id=f"PHONE_{uuid.uuid4().hex[:6]}",
            waba_id="WABA_HANDOFF",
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
            status=status,
            assigned_agent_id=assigned_agent_id,
        )
        session.add(conv)
        await session.commit()
        return conv.id


# ---- POST /conversations/{id}/messages (agent reply) ---------------------


async def test_agent_reply_persists_publishes_and_fans_out(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
    outbound: InMemoryAgentOutbound,
    bus: InMemoryReplyBus,
) -> None:
    conv_id = await _seed_conv(session_factory, seeded["company_id"])

    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_hdr(token),
        json={"text": "Hi, human here."},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["text"] == "Hi, human here."
    assert body["sender_type"] == "agent"
    assert body["direction"] == "outbound"

    # Outbound publish: gateway receives the agent text.
    assert len(outbound.messages) == 1
    published = outbound.messages[0]
    assert published.conversation_id == conv_id
    assert published.text == "Hi, human here."
    assert published.to_wa_id == "15555550100"

    # Bus fanout: subscribers see an agent_reply event.
    assert len(bus.events) == 1
    event = bus.events[0]
    assert isinstance(event, ConversationEvent)
    assert event.type == "agent_reply"
    assert event.sender_type == "agent"
    assert event.text == "Hi, human here."

    # Conversation flipped to HUMAN and picked up the acting agent.
    detail = wired_client.get(f"/api/v1/conversations/{conv_id}", headers=_hdr(token))
    assert detail.status_code == 200
    dbody = detail.json()
    assert dbody["status"] == "human"
    assert dbody["assigned_agent_id"] == str(seeded["admin_user_id"])


async def test_agent_reply_empty_text_rejected(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
    outbound: InMemoryAgentOutbound,
) -> None:
    conv_id = await _seed_conv(session_factory, seeded["company_id"])
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_hdr(token),
        json={"text": "   "},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "conversation.reply.empty"
    assert outbound.messages == []


async def test_agent_reply_forbidden_for_viewer(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    conv_id = await _seed_conv(session_factory, seeded["company_id"])
    token = _login(wired_client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_hdr(token),
        json={"text": "not allowed"},
    )
    assert resp.status_code == 403


async def test_agent_reply_404_on_unknown_conversation(
    wired_client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{uuid.uuid4()}/messages",
        headers=_hdr(token),
        json={"text": "hi"},
    )
    assert resp.status_code == 404


# ---- POST /conversations/{id}/handoff ------------------------------------


async def test_handoff_without_agent_marks_pending(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
    bus: InMemoryReplyBus,
) -> None:
    conv_id = await _seed_conv(session_factory, seeded["company_id"])
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/handoff",
        headers=_hdr(token),
        json={"reason": "customer asked for a human"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "handoff_pending"
    assert body["assigned_agent_id"] is None

    assert len(bus.events) == 1
    event = bus.events[0]
    assert event.type == "handoff"
    assert event.status == "handoff_pending"
    assert event.payload["reason"] == "customer asked for a human"


async def test_handoff_with_agent_marks_human(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
    bus: InMemoryReplyBus,
) -> None:
    conv_id = await _seed_conv(session_factory, seeded["company_id"])
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    target = seeded["admin_user_id"]
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/handoff",
        headers=_hdr(token),
        json={"assigned_agent_id": str(target)},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "human"
    assert body["assigned_agent_id"] == str(target)

    assert bus.events[-1].type == "handoff"
    assert bus.events[-1].assigned_agent_id == target


# ---- POST /conversations/{id}/release ------------------------------------


async def test_release_returns_conversation_to_bot(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
    bus: InMemoryReplyBus,
) -> None:
    conv_id = await _seed_conv(
        session_factory,
        seeded["company_id"],
        status=ConversationStatus.HUMAN,
        assigned_agent_id=seeded["admin_user_id"],
    )
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/release",
        headers=_hdr(token),
        json={"reason": "done"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "bot"
    assert body["assigned_agent_id"] is None

    event = bus.events[-1]
    assert event.type == "status_change"
    assert event.status == "bot"
    assert event.payload["prior_status"] == "human"


async def test_release_with_close_flag_closes_conversation(
    wired_client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    conv_id = await _seed_conv(
        session_factory,
        seeded["company_id"],
        status=ConversationStatus.HUMAN,
        assigned_agent_id=seeded["admin_user_id"],
    )
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        f"/api/v1/conversations/{conv_id}/release",
        headers=_hdr(token),
        json={"close": True},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "closed"


# ---- POST /conversations/agent/presence ----------------------------------


async def test_presence_heartbeat_marks_agent_active(
    wired_client: TestClient,
    seeded: dict[str, Any],
    presence: InMemoryPresenceStore,
) -> None:
    token = _login(wired_client, "admin@acme.example.com", seeded["admin_password"])
    resp = wired_client.post(
        "/api/v1/conversations/agent/presence",
        headers=_hdr(token),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["agent_id"] == str(seeded["admin_user_id"])
    assert body["company_id"] == str(seeded["company_id"])

    active = await presence.active(seeded["company_id"])
    assert active == [seeded["admin_user_id"]]


async def test_presence_heartbeat_forbidden_for_viewer(
    wired_client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(wired_client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = wired_client.post(
        "/api/v1/conversations/agent/presence",
        headers=_hdr(token),
    )
    assert resp.status_code == 403


# ---- SSE surface: `type=` is honoured -----------------------------------


async def test_sse_typed_event_frames_present_in_route_wiring(
    wired_client: TestClient,
    seeded: dict[str, Any],
) -> None:
    """Sanity check that the streaming route is mounted (payload-level SSE assertions
    live in the pure-bus test — TestClient can't cleanly drive a long-lived stream)."""

    schema = wired_client.get("/openapi.json").json()
    paths = schema.get("paths", {})
    assert "/api/v1/conversations/{conversation_id}/stream" in paths
    assert "/api/v1/conversations/{conversation_id}/messages" in paths
    assert "/api/v1/conversations/{conversation_id}/handoff" in paths
    assert "/api/v1/conversations/{conversation_id}/release" in paths
    assert "/api/v1/conversations/agent/presence" in paths
