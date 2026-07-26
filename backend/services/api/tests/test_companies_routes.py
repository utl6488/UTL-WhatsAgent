"""/companies routes."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_get_current_company(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/companies/current", headers=_auth_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == str(seeded["company_id"])
    assert body["slug"] == "acme"
    assert body["name"] == "Acme"


def test_patch_current_company_updates_name_and_settings(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.patch(
        "/api/v1/companies/current",
        headers=_auth_headers(token),
        json={"name": "Acme Corp", "settings": {"timezone": "UTC", "flags": {"beta": True}}},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Acme Corp"
    assert body["settings"]["timezone"] == "UTC"
    assert body["settings"]["flags"] == {"beta": True}


def test_patch_current_company_denied_for_viewer(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.patch(
        "/api/v1/companies/current",
        headers=_auth_headers(token),
        json={"name": "Should Not Apply"},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"]["code"] == "auth.permission.denied"
