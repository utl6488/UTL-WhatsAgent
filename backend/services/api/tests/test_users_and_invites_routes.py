"""/users routes + invite issuance and acceptance."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.email.sender import InMemoryEmailSender


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---- /users list/get/update/deactivate ------------------------------------


def test_list_users_scopes_to_tenant(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/users", headers=_headers(token))
    assert resp.status_code == 200
    emails = sorted(u["email"] for u in resp.json()["items"])
    # invited user is included; other-tenant users would be absent (TenantSession filter).
    assert "admin@acme.example.com" in emails
    assert "viewer@acme.example.com" in emails
    assert "invited@acme.example.com" in emails


def test_update_user_full_name(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.patch(
        f"/api/v1/users/{seeded['viewer_user_id']}",
        headers=_headers(token),
        json={"full_name": "Renamed Viewer"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["full_name"] == "Renamed Viewer"


def test_deactivate_self_forbidden(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.delete(
        f"/api/v1/users/{seeded['admin_user_id']}", headers=_headers(token)
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "user.self_deactivate"


def test_deactivate_flips_status(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.delete(
        f"/api/v1/users/{seeded['viewer_user_id']}", headers=_headers(token)
    )
    assert resp.status_code == 204

    get_resp = client.get(
        f"/api/v1/users/{seeded['viewer_user_id']}", headers=_headers(token)
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "deactivated"


# ---- Role assignment ------------------------------------------------------


def test_assign_and_revoke_role(client: TestClient, seeded: dict[str, Any]) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    agent_role_id = seeded["role_ids"]["agent"]

    resp = client.post(
        f"/api/v1/users/{seeded['viewer_user_id']}/roles",
        headers=_headers(token),
        json={"role_id": str(agent_role_id)},
    )
    assert resp.status_code == 200, resp.text
    assert set(resp.json()["roles"]) == {"viewer", "agent"}

    revoke = client.delete(
        f"/api/v1/users/{seeded['viewer_user_id']}/roles/{agent_role_id}",
        headers=_headers(token),
    )
    assert revoke.status_code == 204

    view = client.get(
        f"/api/v1/users/{seeded['viewer_user_id']}", headers=_headers(token)
    )
    assert view.json()["roles"] == ["viewer"]


# ---- Invite issuance + acceptance -----------------------------------------


def test_invite_and_accept_flow(
    client: TestClient,
    seeded: dict[str, Any],
    email_sender: InMemoryEmailSender,
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])

    resp = client.post(
        "/api/v1/users/invite",
        headers=_headers(token),
        json={
            "email": "new-user@acme.example.com",
            "role_id": str(seeded["role_ids"]["agent"]),
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "new-user@acme.example.com"
    accept_url = body["accept_url"]
    invite_token = accept_url.split("token=", 1)[1]

    # Email was queued.
    assert len(email_sender.sent) == 1
    msg = email_sender.sent[0]
    assert msg.to == "new-user@acme.example.com"
    assert accept_url in msg.body_text

    # Accept the invite.
    accepted = client.post(
        "/api/v1/invites/accept",
        json={
            "token": invite_token,
            "password": "welcome-abc123",
            "full_name": "New User",
        },
    )
    assert accepted.status_code == 200, accepted.text
    acc = accepted.json()
    assert acc["email"] == "new-user@acme.example.com"
    assert acc["company_id"] == str(seeded["company_id"])

    # New user can log in.
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "new-user@acme.example.com", "password": "welcome-abc123"},
    )
    assert login.status_code == 200
    new_token = login.json()["access_token"]

    # Their /me shows the agent role.
    me = client.get("/api/v1/auth/me", headers=_headers(new_token))
    assert me.status_code == 200
    assert "agent" in me.json()["roles"]


def test_invite_duplicate_rejected(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    body = {
        "email": "twice@acme.example.com",
        "role_id": str(seeded["role_ids"]["agent"]),
    }
    resp1 = client.post("/api/v1/users/invite", headers=_headers(token), json=body)
    assert resp1.status_code == 201, resp1.text

    resp2 = client.post("/api/v1/users/invite", headers=_headers(token), json=body)
    assert resp2.status_code == 409
    assert resp2.json()["detail"]["error"]["code"] == "invite.duplicate"


def test_invite_existing_email_rejected(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/users/invite",
        headers=_headers(token),
        json={
            "email": "viewer@acme.example.com",
            "role_id": str(seeded["role_ids"]["agent"]),
        },
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"]["code"] == "invite.user_exists"


def test_invite_denied_for_viewer(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.post(
        "/api/v1/users/invite",
        headers=_headers(token),
        json={"email": "x@acme.example.com", "role_id": str(seeded["role_ids"]["agent"])},
    )
    assert resp.status_code == 403


def test_accept_with_bad_token_400(client: TestClient, seeded: dict[str, Any]) -> None:
    resp = client.post(
        "/api/v1/invites/accept",
        json={
            "token": "does-not-exist.bogus-secret",
            "password": "welcome-abc123",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "invite.invalid"
