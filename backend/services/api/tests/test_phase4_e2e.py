"""End-to-end Phase-4 scenario.

Register a company → owner logs in → invites a user → invitee accepts →
invitee logs in → owner assigns an additional role → invitee hits a
permission-guarded endpoint that requires the newly-granted permission.

Only uses `system_seed` (permission catalog + system roles). Does not use the
pre-provisioned `seeded` tenant.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.email.sender import InMemoryEmailSender


def test_register_invite_accept_login_assign_and_access(
    client: TestClient,
    system_seed: dict[str, Any],
    email_sender: InMemoryEmailSender,
) -> None:
    # 1. Register a fresh company + owner.
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "Fresh Co",
            "company_slug": "fresh-co",
            "owner_email": "owner@fresh.example.com",
            "owner_password": "owner-password-xyz",
            "owner_full_name": "Owner O.",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    assert reg_body["company_slug"] == "fresh-co"

    # 2. Owner logs in.
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@fresh.example.com", "password": "owner-password-xyz"},
    )
    assert login.status_code == 200
    owner_token = login.json()["access_token"]
    owner_hdr = {"Authorization": f"Bearer {owner_token}"}

    # Sanity: owner sees the system-role catalog + no tenant-owned roles yet.
    roles_resp = client.get("/api/v1/roles", headers=owner_hdr)
    assert roles_resp.status_code == 200
    system_role_ids = {r["name"]: r["id"] for r in roles_resp.json()["items"]}
    assert set(system_role_ids) >= {"owner", "admin", "agent", "viewer"}

    # 3. Owner invites a new agent.
    invite = client.post(
        "/api/v1/users/invite",
        headers=owner_hdr,
        json={
            "email": "new@fresh.example.com",
            "role_id": system_role_ids["viewer"],  # start as viewer (read-only)
        },
    )
    assert invite.status_code == 201, invite.text
    accept_url = invite.json()["accept_url"]
    invite_token = accept_url.split("token=", 1)[1]

    # 4. Invitee accepts.
    accepted = client.post(
        "/api/v1/invites/accept",
        json={
            "token": invite_token,
            "password": "invitee-password-abc",
            "full_name": "Newly Joined",
        },
    )
    assert accepted.status_code == 200, accepted.text
    invitee_user_id = accepted.json()["user_id"]

    # 5. Invitee logs in with brand-new credentials.
    invitee_login = client.post(
        "/api/v1/auth/login",
        json={"email": "new@fresh.example.com", "password": "invitee-password-abc"},
    )
    assert invitee_login.status_code == 200
    invitee_token = invitee_login.json()["access_token"]
    invitee_hdr = {"Authorization": f"Bearer {invitee_token}"}

    # As a viewer, the invitee has `kb:read` but NOT `role:manage`.
    me = client.get("/api/v1/auth/me", headers=invitee_hdr)
    assert me.status_code == 200
    perms = set(me.json()["perms"])
    assert "kb:read" in perms
    assert "role:manage" not in perms

    # 6. Owner assigns the invitee the `admin` role (adds `role:manage`, `user:invite`, ...).
    assign = client.post(
        f"/api/v1/users/{invitee_user_id}/roles",
        headers=owner_hdr,
        json={"role_id": system_role_ids["admin"]},
    )
    assert assign.status_code == 200, assign.text
    assert set(assign.json()["roles"]) == {"viewer", "admin"}

    # 7. Invitee's OLD token still lacks the new perms (JWT is immutable), so they
    #    need to re-login to pick them up. This is expected behavior.
    invitee_login_2 = client.post(
        "/api/v1/auth/login",
        json={"email": "new@fresh.example.com", "password": "invitee-password-abc"},
    )
    assert invitee_login_2.status_code == 200
    invitee_hdr_v2 = {"Authorization": f"Bearer {invitee_login_2.json()['access_token']}"}

    # 8. With the fresh token, the invitee can now hit a permission-guarded endpoint
    #    that requires `user:invite` (part of the admin role's bundle).
    downstream_invite = client.post(
        "/api/v1/users/invite",
        headers=invitee_hdr_v2,
        json={
            "email": "chained@fresh.example.com",
            "role_id": system_role_ids["viewer"],
        },
    )
    assert downstream_invite.status_code == 201, downstream_invite.text

    # Email queue should now hold two invite messages.
    invite_emails = [
        m for m in email_sender.sent if "invited" in m.body_text.lower()
    ]
    assert len(invite_emails) == 2
