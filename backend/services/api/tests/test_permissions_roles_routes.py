"""/permissions and /roles routes."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---- /permissions ---------------------------------------------------------


def test_list_permissions_ok(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/permissions", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    codes = {p["code"] for p in resp.json()["items"]}
    assert {"kb:read", "kb:write", "role:manage", "user:invite"} <= codes


def test_list_permissions_denied_for_viewer(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/permissions", headers=_headers(token))
    assert resp.status_code == 403


# ---- /roles ---------------------------------------------------------------


def test_list_roles_includes_system(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/roles", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    role_names = [r["name"] for r in body["items"]]
    # System roles come first, then tenant-owned ones.
    for name in ("owner", "admin", "agent", "viewer"):
        assert name in role_names


def test_create_role_and_verify_permissions(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/roles",
        headers=_headers(token),
        json={
            "name": "reader",
            "description": "read-only for interns",
            "permission_codes": ["kb:read", "conversation:read"],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "reader"
    assert body["is_system"] is False
    assert set(body["permissions"]) == {"kb:read", "conversation:read"}


def test_create_role_rejects_unknown_permission(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/roles",
        headers=_headers(token),
        json={"name": "bad", "permission_codes": ["kb:read", "does.not:exist"]},
    )
    assert resp.status_code == 400
    body = resp.json()["detail"]["error"]
    assert body["code"] == "role.permission_unknown"
    assert body["details"]["missing"] == ["does.not:exist"]


def test_patch_system_role_forbidden(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.patch(
        f"/api/v1/roles/{seeded['role_ids']['admin']}",
        headers=_headers(token),
        json={"name": "renamed"},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"]["code"] == "role.system_immutable"


def test_update_and_delete_tenant_role(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    created = client.post(
        "/api/v1/roles",
        headers=_headers(token),
        json={"name": "temp", "permission_codes": ["kb:read"]},
    )
    role_id = created.json()["id"]

    patched = client.patch(
        f"/api/v1/roles/{role_id}",
        headers=_headers(token),
        json={"name": "temp-renamed", "permission_codes": ["kb:read", "kb:write"]},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "temp-renamed"
    assert set(patched.json()["permissions"]) == {"kb:read", "kb:write"}

    deleted = client.delete(f"/api/v1/roles/{role_id}", headers=_headers(token))
    assert deleted.status_code == 204
