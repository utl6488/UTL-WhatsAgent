"""End-to-end tests for /auth/login, /auth/refresh, /auth/logout, /auth/me."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_login_happy_path(client: TestClient, seeded: dict[str, Any]) -> None:
    body = _login(client, "admin@acme.example.com", seeded["admin_password"])
    assert body["token_type"] == "Bearer"
    assert body["access_token"]
    assert "." in body["refresh_token"]


def test_login_invalid_credentials(client: TestClient, seeded: dict[str, Any]) -> None:
    resp = client.post(
        "/api/v1/auth/login", json={"email": "admin@acme.example.com", "password": "wrong"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"]["code"] == "auth.credentials.invalid"


def test_login_unknown_email_returns_same_401(client: TestClient, seeded: dict[str, Any]) -> None:
    resp = client.post(
        "/api/v1/auth/login", json={"email": "ghost@acme.example.com", "password": "wrong"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"]["code"] == "auth.credentials.invalid"


def test_login_invited_user_forbidden(client: TestClient, seeded: dict[str, Any]) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "invited@acme.example.com", "password": "some-pass"},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"]["code"] == "auth.user.inactive"


def test_me_returns_current_user(client: TestClient, seeded: dict[str, Any]) -> None:
    body = _login(client, "admin@acme.example.com", seeded["admin_password"])
    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200
    payload = me.json()
    assert payload["user_id"] == str(seeded["admin_user_id"])
    assert payload["company_id"] == str(seeded["company_id"])
    assert "kb:read" in payload["perms"]
    assert "kb:write" in payload["perms"]
    assert payload["roles"] == ["admin"]


def test_me_without_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_refresh_rotation(client: TestClient, seeded: dict[str, Any]) -> None:
    body = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}
    )
    assert resp.status_code == 200, resp.text
    rotated = resp.json()
    assert rotated["refresh_token"] != body["refresh_token"]
    assert rotated["access_token"] != body["access_token"]


def test_refresh_reuse_returns_401_and_burns_family(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    body = _login(client, "admin@acme.example.com", seeded["admin_password"])
    # First rotation succeeds.
    resp1 = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}
    )
    assert resp1.status_code == 200

    # Replaying original token = reuse.
    resp2 = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}
    )
    assert resp2.status_code == 401
    assert resp2.json()["detail"]["error"]["code"] == "auth.refresh.reuse_detected"

    # The *new* token from resp1 must now also be dead (whole family got revoked).
    rotated = resp1.json()
    resp3 = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rotated["refresh_token"]}
    )
    assert resp3.status_code == 401


def test_logout_revokes_refresh(client: TestClient, seeded: dict[str, Any]) -> None:
    body = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": body["refresh_token"]},
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert resp.status_code == 204

    # After logout, refresh must fail.
    follow_up = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}
    )
    assert follow_up.status_code == 401
