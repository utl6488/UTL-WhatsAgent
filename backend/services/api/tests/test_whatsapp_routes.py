"""/whatsapp/accounts routes."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.security.tokens import TokenCipher


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_payload(**overrides: Any) -> dict[str, Any]:
    body = {
        "phone_number_id": "1234567890",
        "waba_id": "9876543210",
        "display_phone": "+15551230000",
        "display_name": "Acme Sales",
        "access_token": "meta-access-token-secret",
        "webhook_verify_token": "meta-verify-token-plain",
    }
    body.update(overrides)
    return body


def test_create_and_list_account(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])

    create = client.post(
        "/api/v1/whatsapp/accounts",
        headers=_hdr(token),
        json=_create_payload(),
    )
    assert create.status_code == 201, create.text
    body = create.json()
    assert body["phone_number_id"] == "1234567890"
    # Response must not leak the plaintext access token.
    assert "access_token" not in body
    assert "access_token_encrypted" not in body

    listed = client.get("/api/v1/whatsapp/accounts", headers=_hdr(token))
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1


def test_duplicate_phone_number_id_conflict(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    payload = _create_payload()
    first = client.post("/api/v1/whatsapp/accounts", headers=_hdr(token), json=payload)
    assert first.status_code == 201, first.text

    second = client.post("/api/v1/whatsapp/accounts", headers=_hdr(token), json=payload)
    assert second.status_code == 409
    assert second.json()["detail"]["error"]["code"] == "whatsapp.account.phone_taken"


def test_update_rotates_access_token(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    created = client.post(
        "/api/v1/whatsapp/accounts", headers=_hdr(token), json=_create_payload()
    )
    account_id = created.json()["id"]

    resp = client.patch(
        f"/api/v1/whatsapp/accounts/{account_id}",
        headers=_hdr(token),
        json={"access_token": "rotated-token"},
    )
    assert resp.status_code == 200, resp.text
    # Response still doesn't leak the plaintext.
    assert "access_token" not in resp.json()


def test_delete_soft_deletes(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    created = client.post(
        "/api/v1/whatsapp/accounts", headers=_hdr(token), json=_create_payload()
    )
    account_id = created.json()["id"]

    delete = client.delete(f"/api/v1/whatsapp/accounts/{account_id}", headers=_hdr(token))
    assert delete.status_code == 204

    listed = client.get("/api/v1/whatsapp/accounts", headers=_hdr(token))
    assert listed.json()["items"] == []


def test_viewer_denied(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/whatsapp/accounts", headers=_hdr(token))
    assert resp.status_code == 403


def test_token_cipher_roundtrip() -> None:
    cipher = TokenCipher(kek="unit-test-kek-value-32-bytes-please")
    ciphertext = cipher.encrypt("real-meta-token")
    assert ciphertext != "real-meta-token"
    assert cipher.decrypt(ciphertext) == "real-meta-token"
