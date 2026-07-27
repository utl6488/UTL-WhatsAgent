"""Phase-9 /ai routes: config GET/PATCH + /analytics/llm-cost."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from utl_shared.models import AiConfig, LlmUsage


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_get_ai_config_lazy_creates_default_row(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    """First call to /ai/config for a tenant creates the AiConfig + default prompt."""

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/ai/config", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["default_provider"] == "openai"
    assert body["default_model"] == "gpt-4o-mini"
    assert body["temperature"] == 0.3
    assert body["fallback_chain"] == []
    assert body["budget_usd_month"] == "0.00" or Decimal(body["budget_usd_month"]) == 0

    # A row now exists in the DB.
    from sqlalchemy import select

    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(AiConfig).where(AiConfig.company_id == seeded["company_id"])
            )
        ).all()
    assert len(rows) == 1


async def test_patch_ai_config_updates_selected_fields(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])

    # Ensure the row exists via a GET first.
    client.get("/api/v1/ai/config", headers=_hdr(token))

    resp = client.patch(
        "/api/v1/ai/config",
        headers=_hdr(token),
        json={
            "default_provider": "anthropic",
            "default_model": "claude-3-5-sonnet-latest",
            "temperature": 0.7,
            "fallback_chain": ["openai/gpt-4o-mini"],
            "budget_usd_month": "25.00",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["default_provider"] == "anthropic"
    assert body["default_model"] == "claude-3-5-sonnet-latest"
    assert body["temperature"] == 0.7
    assert body["fallback_chain"] == ["openai/gpt-4o-mini"]
    assert Decimal(body["budget_usd_month"]) == Decimal("25.00")


async def test_patch_ai_config_rejects_empty_body(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    client.get("/api/v1/ai/config", headers=_hdr(token))

    resp = client.patch("/api/v1/ai/config", headers=_hdr(token), json={})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "ai.config.empty"


async def test_patch_ai_config_rejects_malformed_fallback_chain(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    client.get("/api/v1/ai/config", headers=_hdr(token))

    resp = client.patch(
        "/api/v1/ai/config",
        headers=_hdr(token),
        json={"fallback_chain": ["no-provider-prefix"]},
    )
    assert resp.status_code == 422


async def test_patch_ai_config_requires_company_update_permission(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.patch(
        "/api/v1/ai/config",
        headers=_hdr(token),
        json={"temperature": 0.5},
    )
    assert resp.status_code == 403


async def test_ai_config_isolated_between_tenants(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    """Tenant A's PATCH must NOT touch tenant B's AiConfig row."""

    from utl_shared.models import Company
    from utl_shared.models.enums import CompanyStatus

    async with session_factory() as session:
        other = Company(slug="other-ai", name="Other AI", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.flush()
        session.add(AiConfig(company_id=other.id, temperature=0.9))
        await session.commit()

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    client.patch(
        "/api/v1/ai/config",
        headers=_hdr(token),
        json={"temperature": 0.1},
    )

    from sqlalchemy import select

    async with session_factory() as session:
        other_cfg = (
            await session.scalars(select(AiConfig).where(AiConfig.company_id == other.id))
        ).one()
    assert other_cfg.temperature == 0.9


# ---- Analytics ---------------------------------------------------------


async def test_analytics_llm_cost_returns_grouped_totals(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        for offset, cost in [(0, "0.50"), (1, "0.25"), (2, "0.75")]:
            session.add(
                LlmUsage(
                    company_id=seeded["company_id"],
                    provider="openai",
                    model="openai/gpt-4o-mini",
                    prompt_tokens=100,
                    completion_tokens=50,
                    total_tokens=150,
                    cost_usd=Decimal(cost),
                    latency_ms=100,
                    created_at=now - timedelta(days=offset),
                )
            )
        await session.commit()

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/ai/analytics/llm-cost?days=7", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["group_by"] == "day"
    assert len(body["items"]) == 3
    assert abs(body["total_cost_usd"] - 1.5) < 0.001


async def test_analytics_llm_cost_group_by_model(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    async with session_factory() as session:
        session.add(
            LlmUsage(
                company_id=seeded["company_id"],
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
                cost_usd=Decimal("0.10"),
                latency_ms=100,
            )
        )
        session.add(
            LlmUsage(
                company_id=seeded["company_id"],
                provider="anthropic",
                model="anthropic/claude-3-haiku-20240307",
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
                cost_usd=Decimal("0.20"),
                latency_ms=100,
            )
        )
        await session.commit()

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/ai/analytics/llm-cost?group_by=model", headers=_hdr(token))
    assert resp.status_code == 200
    buckets = {item["bucket"]: item["cost_usd"] for item in resp.json()["items"]}
    assert buckets["openai/gpt-4o-mini"] == 0.1
    assert buckets["anthropic/claude-3-haiku-20240307"] == 0.2


async def test_analytics_llm_cost_isolated_between_tenants(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    """LLM spend from tenant B must NOT show up in tenant A's analytics."""

    from utl_shared.models import Company
    from utl_shared.models.enums import CompanyStatus

    async with session_factory() as session:
        other = Company(slug="cost-other", name="Cost Other", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.flush()
        session.add(
            LlmUsage(
                company_id=other.id,
                provider="openai",
                model="openai/gpt-4o",
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
                cost_usd=Decimal("99.00"),
                latency_ms=100,
            )
        )
        await session.commit()

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/ai/analytics/llm-cost", headers=_hdr(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["total_cost_usd"] == 0.0


async def test_analytics_readable_by_viewer_with_analytics_read(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    """The `viewer` role carries `analytics:read` — GET must succeed with no data."""

    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/ai/analytics/llm-cost", headers=_hdr(token))
    assert resp.status_code == 200
    assert resp.json()["items"] == []


async def test_analytics_requires_authentication(client: TestClient) -> None:
    resp = client.get("/api/v1/ai/analytics/llm-cost")
    assert resp.status_code in (401, 403)
