"""Phase-10 /prompts registry: list/create/version/publish + cache invalidation."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient

from utl_shared.models import AiConfig, Prompt, SemanticCacheEntry


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_create_prompt_returns_v1(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.post(
        "/api/v1/prompts",
        headers=_hdr(token),
        json={"name": "greeting", "system_message": "Greet the user warmly."},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "greeting"
    assert body["version"] == 1


async def test_create_prompt_duplicate_name_conflicts(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    payload = {"name": "greeting-2", "system_message": "hi"}
    r1 = client.post("/api/v1/prompts", headers=_hdr(token), json=payload)
    assert r1.status_code == 201
    r2 = client.post("/api/v1/prompts", headers=_hdr(token), json=payload)
    assert r2.status_code == 409
    assert r2.json()["detail"]["error"]["code"] == "prompt.name_conflict"


async def test_create_version_bumps_number(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    v1 = client.post(
        "/api/v1/prompts",
        headers=_hdr(token),
        json={"name": "helpdesk", "system_message": "old"},
    ).json()
    v2 = client.post(
        f"/api/v1/prompts/{v1['id']}/versions",
        headers=_hdr(token),
        json={"system_message": "new"},
    )
    assert v2.status_code == 201, v2.text
    body = v2.json()
    assert body["name"] == "helpdesk"
    assert body["version"] == 2
    assert body["system_message"] == "new"


async def test_list_prompts_orders_by_name_and_version_desc(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    p = client.post(
        "/api/v1/prompts",
        headers=_hdr(token),
        json={"name": "svc", "system_message": "v1"},
    ).json()
    client.post(
        f"/api/v1/prompts/{p['id']}/versions",
        headers=_hdr(token),
        json={"system_message": "v2"},
    )
    listed = client.get("/api/v1/prompts", headers=_hdr(token))
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [i["version"] for i in items] == [2, 1]


async def test_publish_flips_active_prompt_and_invalidates_cache(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    """Publishing v2 must (a) update AiConfig.active_prompt_id and (b) drop v1 cache rows."""

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    v1 = client.post(
        "/api/v1/prompts",
        headers=_hdr(token),
        json={"name": "kb-fallback", "system_message": "v1"},
    ).json()
    v2 = client.post(
        f"/api/v1/prompts/{v1['id']}/versions",
        headers=_hdr(token),
        json={"system_message": "v2"},
    ).json()

    # Seed one cache entry per version, each scoped to its own prompt row (mirrors
    # what SemanticCache.write does in the worker).
    v1_id = uuid.UUID(v1["id"])
    v2_id = uuid.UUID(v2["id"])
    async with session_factory() as session:
        for prompt_id, version, reply in (
            (v1_id, 1, "old"),
            (v2_id, 2, "new"),
        ):
            session.add(
                SemanticCacheEntry(
                    company_id=seeded["company_id"],
                    prompt_id=prompt_id,
                    prompt_version=version,
                    query_hash=f"h-{version}",
                    query_text=f"q-{version}",
                    reply_text=reply,
                    reply_model="openai/gpt-4o-mini",
                    reply_provider="openai",
                )
            )
        await session.commit()

    resp = client.post(f"/api/v1/prompts/{v2['id']}/publish", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == v2["id"]

    # AiConfig now points at v2.
    from sqlalchemy import select

    async with session_factory() as session:
        cfg = (
            await session.scalars(
                select(AiConfig).where(AiConfig.company_id == seeded["company_id"])
            )
        ).one()
        assert str(cfg.active_prompt_id) == v2["id"]

        remaining = (
            await session.scalars(
                select(SemanticCacheEntry).where(
                    SemanticCacheEntry.company_id == seeded["company_id"]
                )
            )
        ).all()
    # v1's entry dropped; v2's kept.
    assert len(remaining) == 1
    assert remaining[0].prompt_version == 2


async def test_publish_denied_without_company_update(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    # Have to create the prompt as admin first.
    admin_token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    p = client.post(
        "/api/v1/prompts",
        headers=_hdr(admin_token),
        json={"name": "denied", "system_message": "v1"},
    ).json()
    resp = client.post(f"/api/v1/prompts/{p['id']}/publish", headers=_hdr(token))
    assert resp.status_code == 403


async def test_prompt_isolated_between_tenants(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    from utl_shared.models import Company
    from utl_shared.models.enums import CompanyStatus

    async with session_factory() as session:
        other = Company(slug="prompt-other", name="Other", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.flush()
        session.add(
            Prompt(
                company_id=other.id,
                name="secret",
                version=1,
                system_message="hidden",
            )
        )
        await session.commit()

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    listed = client.get("/api/v1/prompts", headers=_hdr(token))
    assert listed.status_code == 200
    assert all(item["name"] != "secret" for item in listed.json()["items"])
