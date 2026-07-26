"""/conversations routes: list, get, messages cursor pagination + Phase-6 E2E."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient

from utl_shared.models import WhatsAppAccount

# The ai-worker code lives under a separate `services/ai-worker/app` package tree that
# collides with `services/api/app` on the shared `app` name — so we can't import it here.
# The Phase-6 exit criterion "webhook → row visible via API within 1s" is covered end-to-end
# in `services/ai-worker/tests/test_phase6_e2e.py`, which runs the InboundConsumer against
# an aiosqlite factory shared with the API. Here we assert the read-side contract only:
# rows written by *any* producer are surfaced under `/conversations`.


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _seed_whatsapp_account(session_factory: Any, company_id: uuid.UUID) -> uuid.UUID:
    async with session_factory() as session:
        account = WhatsAppAccount(
            company_id=company_id,
            phone_number_id="PHONE_A",
            waba_id="WABA_A",
            display_phone="+15551230000",
            access_token_encrypted="ct",
            webhook_verify_token="vt",
        )
        session.add(account)
        await session.commit()
        return account.id


async def _seed_conversation_with_messages(
    session_factory: Any,
    company_id: uuid.UUID,
    account_id: uuid.UUID,
    wa_id: str,
    wamids: list[str],
) -> uuid.UUID:
    from datetime import UTC, datetime, timedelta

    from utl_shared.models import Conversation, Message
    from utl_shared.models.enums import (
        MessageContentType,
        MessageDirection,
        MessageSenderType,
        MessageStatus,
    )

    async with session_factory() as session:
        base = datetime.now(UTC)
        conv = Conversation(
            company_id=company_id,
            whatsapp_account_id=account_id,
            contact_wa_id=wa_id,
            contact_name="Alice",
            last_message_at=base,
        )
        session.add(conv)
        await session.flush()
        for i, wamid in enumerate(wamids):
            when = base + timedelta(seconds=i)
            session.add(
                Message(
                    company_id=company_id,
                    conversation_id=conv.id,
                    wamid=wamid,
                    direction=MessageDirection.INBOUND,
                    sender_type=MessageSenderType.CUSTOMER,
                    content_type=MessageContentType.TEXT,
                    text=f"msg-{i}",
                    payload={},
                    status=MessageStatus.RECEIVED,
                    sent_at=when,
                    created_at=when,
                )
            )
        await session.commit()
        return conv.id


async def test_list_conversations_empty_by_default(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/conversations", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == []


async def test_conversation_and_messages_visible_after_seed(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    account_id = await _seed_whatsapp_account(session_factory, seeded["company_id"])
    conv_id = await _seed_conversation_with_messages(
        session_factory,
        seeded["company_id"],
        account_id,
        "15555550100",
        ["wamid.1", "wamid.2", "wamid.3"],
    )

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])

    # List — one conversation, most-recent first.
    listed = client.get("/api/v1/conversations", headers=_hdr(token))
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["contact_wa_id"] == "15555550100"
    assert items[0]["id"] == str(conv_id)

    # Detail
    detail = client.get(f"/api/v1/conversations/{conv_id}", headers=_hdr(token))
    assert detail.status_code == 200
    assert detail.json()["contact_name"] == "Alice"

    # Messages — descending order, no cursor since 3 < limit.
    msgs = client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=_hdr(token)
    )
    assert msgs.status_code == 200, msgs.text
    body = msgs.json()
    assert [m["wamid"] for m in body["items"]] == ["wamid.3", "wamid.2", "wamid.1"]
    assert body["next_cursor"] is None


async def test_messages_cursor_pagination(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    account_id = await _seed_whatsapp_account(session_factory, seeded["company_id"])
    conv_id = await _seed_conversation_with_messages(
        session_factory,
        seeded["company_id"],
        account_id,
        "15555550101",
        [f"wamid.{i}" for i in range(5)],
    )

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    first_page = client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=2",
        headers=_hdr(token),
    )
    assert first_page.status_code == 200
    first_body = first_page.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"] is not None

    second_page = client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=2&cursor={first_body['next_cursor']}",
        headers=_hdr(token),
    )
    assert second_page.status_code == 200
    second_body = second_page.json()
    assert len(second_body["items"]) == 2
    # No overlap between the pages.
    ids_a = {m["id"] for m in first_body["items"]}
    ids_b = {m["id"] for m in second_body["items"]}
    assert not (ids_a & ids_b)


async def test_get_unknown_conversation_returns_404(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get(
        f"/api/v1/conversations/{uuid.uuid4()}", headers=_hdr(token)
    )
    assert resp.status_code == 404


async def test_cross_tenant_conversation_hidden(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    """A conversation belonging to another company must not be visible."""

    from utl_shared.models import Company, Conversation
    from utl_shared.models.enums import CompanyStatus

    async with session_factory() as session:
        other = Company(slug="other", name="Other Co", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.flush()
        account = WhatsAppAccount(
            company_id=other.id,
            phone_number_id="PHONE_B",
            waba_id="WABA_B",
            display_phone="+15559990000",
            access_token_encrypted="ct",
            webhook_verify_token="vt",
        )
        session.add(account)
        await session.flush()
        conv = Conversation(
            company_id=other.id,
            whatsapp_account_id=account.id,
            contact_wa_id="15555550100",
        )
        session.add(conv)
        await session.commit()
        stray_id = conv.id

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])

    listed = client.get("/api/v1/conversations", headers=_hdr(token))
    assert listed.json()["items"] == []

    detail = client.get(f"/api/v1/conversations/{stray_id}", headers=_hdr(token))
    assert detail.status_code == 404
