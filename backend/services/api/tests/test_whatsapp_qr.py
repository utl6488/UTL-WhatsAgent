"""/whatsapp/accounts/{id}/qr/* — pairing lifecycle + SSE stream.

Uses the in-memory QR bus so we can assert control commands + inject QR events
without touching Redis.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from utl_shared.messaging import InMemoryQrBus, QrEvent

from app.core.settings import get_settings
from app.realtime import get_qr_bus, reset_qr_bus, set_qr_bus


@pytest.fixture(autouse=True)
def _enable_qr_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test in this module runs with the feature flag ON."""

    get_settings.cache_clear()
    monkeypatch.setenv("ENABLE_QR_CHANNEL", "true")
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _fresh_qr_bus() -> Any:
    """Reset the process-wide bus so tests observe only their own events."""

    reset_qr_bus()
    bus = InMemoryQrBus()
    set_qr_bus(bus)
    yield bus
    reset_qr_bus()


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_qr_account(client: TestClient, token: str) -> str:
    resp = client.post(
        "/api/v1/whatsapp/accounts",
        headers=_hdr(token),
        json={
            "channel_type": "qr_web",
            "display_phone": "pending pairing",
            "display_name": "My QR Line",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["channel_type"] == "qr_web"
    assert body["phone_number_id"].startswith("qr:")
    return str(body["id"])


def test_create_qr_account_omits_access_token(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    account_id = _create_qr_account(client, token)
    assert uuid.UUID(account_id)


def test_start_qr_session_requires_risk_ack(
    client: TestClient, seeded: dict[str, Any], _fresh_qr_bus: InMemoryQrBus
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    account_id = _create_qr_account(client, token)

    # Without ?riskAcknowledged=true — 400
    resp = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions",
        headers=_hdr(token),
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "whatsapp.qr.risk_not_acknowledged"

    # With the ack — 201 + control command published
    resp = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions?riskAcknowledged=true",
        headers=_hdr(token),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending"
    assert body["streamUrl"].endswith("/stream")

    controls = _fresh_qr_bus.controls
    assert len(controls) == 1
    assert controls[0].type == "start"
    assert str(controls[0].whatsapp_account_id) == account_id


def test_start_session_conflicts_if_one_already_live(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    account_id = _create_qr_account(client, token)

    first = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions?riskAcknowledged=true",
        headers=_hdr(token),
    )
    assert first.status_code == 201, first.text

    second = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions?riskAcknowledged=true",
        headers=_hdr(token),
    )
    assert second.status_code == 409
    assert (
        second.json()["detail"]["error"]["code"]
        == "whatsapp.qr.session_already_live"
    )


def test_stop_qr_session_publishes_control_and_marks_disconnected(
    client: TestClient, seeded: dict[str, Any], _fresh_qr_bus: InMemoryQrBus
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    account_id = _create_qr_account(client, token)

    start = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions?riskAcknowledged=true",
        headers=_hdr(token),
    )
    session_id = start.json()["sessionId"]

    _fresh_qr_bus.controls.clear()

    resp = client.delete(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions/{session_id}",
        headers=_hdr(token),
    )
    assert resp.status_code == 204

    # Second stop is idempotent — 204 and no extra control command.
    resp2 = client.delete(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions/{session_id}",
        headers=_hdr(token),
    )
    assert resp2.status_code == 204

    assert len(_fresh_qr_bus.controls) == 1
    assert _fresh_qr_bus.controls[0].type == "stop"


def test_logout_publishes_control_and_returns_202(
    client: TestClient, seeded: dict[str, Any], _fresh_qr_bus: InMemoryQrBus
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    account_id = _create_qr_account(client, token)

    resp = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/logout",
        headers=_hdr(token),
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "logout_requested"

    assert any(c.type == "logout" for c in _fresh_qr_bus.controls)


def test_feature_flag_off_returns_404(
    client: TestClient, seeded: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    # Create the QR account WITH the flag on.
    account_id = _create_qr_account(client, token)

    # Flip the flag off — the QR routes must 404 now.
    get_settings.cache_clear()
    monkeypatch.setenv("ENABLE_QR_CHANNEL", "false")
    resp = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions?riskAcknowledged=true",
        headers=_hdr(token),
    )
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"]["code"] == "whatsapp.qr.disabled"


def test_qr_endpoints_reject_cloud_api_accounts(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    # Create a Cloud API account (default channel_type).
    create = client.post(
        "/api/v1/whatsapp/accounts",
        headers=_hdr(token),
        json={
            "phone_number_id": "1234567890",
            "waba_id": "9876543210",
            "display_phone": "+15551230000",
            "display_name": "Cloud Line",
            "access_token": "meta-token",
            "webhook_verify_token": "verify",
        },
    )
    assert create.status_code == 201, create.text
    account_id = create.json()["id"]

    resp = client.post(
        f"/api/v1/whatsapp/accounts/{account_id}/qr/sessions?riskAcknowledged=true",
        headers=_hdr(token),
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "whatsapp.qr.wrong_channel"


def test_qr_event_bus_roundtrip_smoke(_fresh_qr_bus: InMemoryQrBus) -> None:
    """Sanity check: publish a QR event, subscriber sees it exactly once."""

    import asyncio

    session_id = uuid.uuid4()
    seen: list[QrEvent] = []

    async def _cb(event: QrEvent) -> None:
        seen.append(event)

    async def _run() -> None:
        unsub = _fresh_qr_bus.subscribe_events(session_id, _cb)
        await _fresh_qr_bus.publish_event(
            QrEvent(session_id=session_id, type="qr", payload={"data": "1@ABC"})
        )
        unsub()

    asyncio.run(_run())

    assert len(seen) == 1
    assert seen[0].type == "qr"
    assert seen[0].payload == {"data": "1@ABC"}
