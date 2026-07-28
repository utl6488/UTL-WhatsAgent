"""Phase 12 — analytics + billing + rollup + invoice exit-criteria tests.

Covers:

* `/analytics/overview` returns non-empty numbers after synthetic traffic + a rollup pass
* `/analytics/volume`, `/analytics/resolution`, `/analytics/agents` read from rollup + facts
* `/analytics/csat` and `/analytics/intents` return the documented stub shape
* `/billing/plan` returns the tenant's active subscription (free plan seeded by fixture)
* `/billing/usage/current` reflects the just-refreshed monthly rollup and plan limits
* `/billing/invoices` lists invoices produced by the generator
* Monthly rollup is idempotent (running twice produces one row per month)
* Month-end invoice generator produces one invoice row with correct snapshot
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app.analytics.rollups import refresh_daily_rollup, refresh_monthly_rollup
from app.billing.invoice_service import generate_invoice_for_month
from fastapi.testclient import TestClient
from sqlalchemy import select
from utl_shared.db.session import TenantSession
from utl_shared.models import (
    BillingPlan,
    Conversation,
    Invoice,
    LlmUsage,
    Message,
    Subscription,
    UsageDailyRollup,
    UsageMonthlyRollup,
    WhatsAppAccount,
)
from utl_shared.models.enums import (
    ConversationStatus,
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
)


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _seed_starter_plan(session_factory: Any) -> uuid.UUID:
    """Add the `starter` plan alongside the fixture's `free` — needed by budget-cap tests."""

    async with session_factory() as session:
        plan = BillingPlan(
            code="starter",
            name="Starter",
            price_usd_month=Decimal("49.00"),
            limits={
                "api_rpm": 300,
                "conversations_month": 5000,
                "budget_daily_usd": 10,
                "budget_monthly_usd": 200,
            },
            features={"semantic_cache": True},
        )
        session.add(plan)
        await session.commit()
        return plan.id


async def _seed_active_subscription(
    session_factory: Any,
    company_id: uuid.UUID,
    plan_id: uuid.UUID,
) -> uuid.UUID:
    async with session_factory() as session:
        now = datetime.now(UTC)
        sub = Subscription(
            company_id=company_id,
            plan_id=plan_id,
            status="active",
            current_period_start=now.replace(day=1, hour=0, minute=0, second=0, microsecond=0),
            current_period_end=(now + timedelta(days=30)),
        )
        session.add(sub)
        await session.commit()
        return sub.id


async def _seed_traffic(
    session_factory: Any,
    company_id: uuid.UUID,
    *,
    inbound: int,
    outbound: int,
    llm_cost_usd: str = "0.20",
) -> None:
    async with session_factory() as session:
        account = WhatsAppAccount(
            company_id=company_id,
            phone_number_id="PHONE_P12",
            waba_id="WABA_P12",
            display_phone="+15559990000",
            access_token_encrypted="ct",
            webhook_verify_token="vt",
        )
        session.add(account)
        await session.flush()

        conv = Conversation(
            company_id=company_id,
            whatsapp_account_id=account.id,
            contact_wa_id="15550001111",
            status=ConversationStatus.BOT,
            last_message_at=datetime.now(UTC),
        )
        session.add(conv)
        await session.flush()

        for i in range(inbound):
            session.add(
                Message(
                    company_id=company_id,
                    conversation_id=conv.id,
                    wamid=f"wamid.in.p12.{uuid.uuid4()}",
                    direction=MessageDirection.INBOUND,
                    sender_type=MessageSenderType.CUSTOMER,
                    content_type=MessageContentType.TEXT,
                    text=f"hello {i}",
                    status=MessageStatus.RECEIVED,
                )
            )
        for i in range(outbound):
            session.add(
                Message(
                    company_id=company_id,
                    conversation_id=conv.id,
                    wamid=f"wamid.out.p12.{uuid.uuid4()}",
                    direction=MessageDirection.OUTBOUND,
                    sender_type=MessageSenderType.BOT,
                    content_type=MessageContentType.TEXT,
                    text=f"reply {i}",
                    status=MessageStatus.SENT,
                )
            )

        # LLM usage row so the analytics/billing cost columns are populated too.
        session.add(
            LlmUsage(
                company_id=company_id,
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
                cost_usd=Decimal(llm_cost_usd),
                latency_ms=100,
            )
        )
        await session.commit()


# ---- Analytics -----------------------------------------------------------


async def test_analytics_overview_reflects_synthetic_traffic(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    await _seed_traffic(session_factory, company_id, inbound=3, outbound=2, llm_cost_usd="0.15")

    # Run the daily rollup pass so the overview endpoint has data to read.
    async with TenantSession(session_factory, company_id) as session:
        await refresh_daily_rollup(session, company_id)

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/analytics/overview?days=7", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["messages_total"] == 5
    assert body["messages_in"] == 3
    assert body["messages_out"] == 2
    assert body["conversations_opened"] >= 1
    assert body["llm_calls"] == 1
    assert body["llm_cost_usd"] == pytest.approx(0.15, abs=1e-3)


async def test_analytics_volume_returns_daily_series(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    await _seed_traffic(session_factory, company_id, inbound=1, outbound=1)
    async with TenantSession(session_factory, company_id) as session:
        await refresh_daily_rollup(session, company_id)

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/analytics/volume?days=3", headers=_hdr(token))
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) >= 1
    row = body["items"][-1]
    assert row["messages_in"] >= 1
    assert row["messages_out"] >= 1


async def test_analytics_resolution_totals(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    await _seed_traffic(session_factory, company_id, inbound=2, outbound=2)
    async with TenantSession(session_factory, company_id) as session:
        await refresh_daily_rollup(session, company_id)

    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/analytics/resolution?days=7", headers=_hdr(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["totals"]["opened"] >= 1
    assert body["totals"]["handoffs"] == 0  # no agent messages seeded


async def test_analytics_csat_and_intents_are_documented_stubs(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    for path in ("/api/v1/analytics/csat", "/api/v1/analytics/intents"):
        resp = client.get(path, headers=_hdr(token))
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["items"] == []
        assert "note" in body


async def test_analytics_endpoints_require_analytics_read(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    # No login → 401
    for path in (
        "/api/v1/analytics/overview",
        "/api/v1/analytics/volume",
        "/api/v1/analytics/resolution",
        "/api/v1/analytics/agents",
        "/api/v1/analytics/csat",
        "/api/v1/analytics/intents",
    ):
        resp = client.get(path)
        assert resp.status_code in (401, 403)


# ---- Rollup idempotency + isolation -------------------------------------


async def test_refresh_daily_rollup_is_idempotent(
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    await _seed_traffic(session_factory, company_id, inbound=2, outbound=1)

    async with TenantSession(session_factory, company_id) as session:
        await refresh_daily_rollup(session, company_id)
    async with TenantSession(session_factory, company_id) as session:
        await refresh_daily_rollup(session, company_id)

    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(UsageDailyRollup).where(UsageDailyRollup.company_id == company_id)
            )
        ).all()
    # A single day of traffic → a single (company_id, day) rollup row after two passes.
    assert len(rows) == 1
    assert rows[0].messages_in == 2
    assert rows[0].messages_out == 1


async def test_refresh_monthly_rollup_is_idempotent(
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    await _seed_traffic(session_factory, company_id, inbound=3, outbound=3, llm_cost_usd="0.42")

    async with TenantSession(session_factory, company_id) as session:
        ym = await refresh_monthly_rollup(session, company_id)
    async with TenantSession(session_factory, company_id) as session:
        await refresh_monthly_rollup(session, company_id)

    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(UsageMonthlyRollup).where(
                    UsageMonthlyRollup.company_id == company_id,
                    UsageMonthlyRollup.year_month == ym,
                )
            )
        ).all()
    assert len(rows) == 1
    assert rows[0].messages_in == 3
    assert rows[0].messages_out == 3
    assert Decimal(rows[0].llm_cost_usd) == Decimal("0.42")


# ---- Invoice generation -------------------------------------------------


async def test_generate_invoice_snapshots_plan_and_usage(
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]

    # Attach the fixture's `free` plan as an active subscription.
    async with session_factory() as session:
        free = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == "free"))
        ).one()
    await _seed_active_subscription(session_factory, company_id, free.id)

    # Seed a small amount of usage in the current month.
    await _seed_traffic(session_factory, company_id, inbound=1, outbound=1, llm_cost_usd="0.10")

    now = datetime.now(UTC)
    year_month = f"{now.year:04d}-{now.month:02d}"

    async with TenantSession(session_factory, company_id) as session:
        await refresh_monthly_rollup(session, company_id, year_month=year_month)

    async with TenantSession(session_factory, company_id) as session:
        invoice = await generate_invoice_for_month(session, company_id, year_month=year_month)

    assert invoice is not None
    assert invoice.plan_code == "free"
    # Free plan is $0/mo → subtotal is 0 (no overage since usage is well under any limits).
    assert invoice.subtotal_usd_cents == 0
    assert isinstance(invoice.line_items, list)
    assert any(li["kind"] == "plan_base" for li in invoice.line_items)


async def test_generate_invoice_is_idempotent(
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    async with session_factory() as session:
        free = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == "free"))
        ).one()
    await _seed_active_subscription(session_factory, company_id, free.id)

    now = datetime.now(UTC)
    year_month = f"{now.year:04d}-{now.month:02d}"

    async with TenantSession(session_factory, company_id) as session:
        first = await generate_invoice_for_month(session, company_id, year_month=year_month)
    async with TenantSession(session_factory, company_id) as session:
        second = await generate_invoice_for_month(session, company_id, year_month=year_month)

    assert first is not None and second is not None
    assert first.id == second.id
    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(Invoice).where(Invoice.company_id == company_id)
            )
        ).all()
    assert len(rows) == 1


async def test_generate_invoice_includes_llm_overage_line_item(
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    starter_id = await _seed_starter_plan(session_factory)
    await _seed_active_subscription(session_factory, company_id, starter_id)

    # Starter plan: budget_monthly_usd=200. Push cost above it.
    async with session_factory() as session:
        session.add(
            LlmUsage(
                company_id=company_id,
                provider="openai",
                model="openai/gpt-4o-mini",
                prompt_tokens=1_000_000,
                completion_tokens=200_000,
                total_tokens=1_200_000,
                cost_usd=Decimal("250.00"),
                latency_ms=500,
            )
        )
        await session.commit()

    now = datetime.now(UTC)
    year_month = f"{now.year:04d}-{now.month:02d}"

    async with TenantSession(session_factory, company_id) as session:
        await refresh_monthly_rollup(session, company_id, year_month=year_month)
    async with TenantSession(session_factory, company_id) as session:
        invoice = await generate_invoice_for_month(session, company_id, year_month=year_month)

    assert invoice is not None
    assert invoice.plan_code == "starter"
    # base 49.00 (4900c) + overage 50.00 (5000c) = 9900c
    assert invoice.subtotal_usd_cents == 9900
    kinds = {li["kind"] for li in invoice.line_items}
    assert kinds == {"plan_base", "llm_overage"}


# ---- Billing endpoints --------------------------------------------------


async def test_billing_plan_returns_active_subscription(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    async with session_factory() as session:
        free = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == "free"))
        ).one()
    await _seed_active_subscription(session_factory, seeded["company_id"], free.id)

    # `viewer` carries billing:read in the fixture; `admin` deliberately does not.
    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/billing/plan", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["plan"]["code"] == "free"
    assert body["subscription"]["status"] == "active"


async def test_billing_usage_current_folds_plan_limits(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    async with session_factory() as session:
        free = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == "free"))
        ).one()
        # Give the free plan an explicit limits payload for this test — the fixture's
        # bare-bones plan seed omits it.
        free.limits = {
            "api_rpm": 60,
            "conversations_month": 500,
            "budget_daily_usd": 1,
            "budget_monthly_usd": 20,
        }
        await session.commit()
    await _seed_active_subscription(session_factory, company_id, free.id)
    await _seed_traffic(session_factory, company_id, inbound=2, outbound=1, llm_cost_usd="0.30")

    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/billing/usage/current", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["plan_code"] == "free"
    assert body["usage"]["messages_in"] == 2
    assert body["usage"]["messages_out"] == 1
    assert body["usage"]["llm_cost_usd"] == pytest.approx(0.30, abs=1e-3)
    assert body["limits"]["conversations_month"] == 500
    assert body["remaining"]["conversations_month"] == 499  # opened 1


async def test_billing_invoices_list_returns_generated_rows(
    client: TestClient,
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    company_id = seeded["company_id"]
    async with session_factory() as session:
        free = (
            await session.scalars(select(BillingPlan).where(BillingPlan.code == "free"))
        ).one()
    await _seed_active_subscription(session_factory, company_id, free.id)

    now = datetime.now(UTC)
    year_month = f"{now.year:04d}-{now.month:02d}"
    async with TenantSession(session_factory, company_id) as session:
        await generate_invoice_for_month(session, company_id, year_month=year_month)

    token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/billing/invoices", headers=_hdr(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["items"]) >= 1
    inv = body["items"][0]
    assert inv["plan_code"] == "free"
    assert inv["status"] == "issued"


async def test_billing_endpoints_require_billing_read(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    # The fixture's `admin` role deliberately excludes `billing:read`; use viewer instead.
    admin_token = _login(client, "admin@acme.example.com", seeded["admin_password"])
    resp = client.get("/api/v1/billing/plan", headers=_hdr(admin_token))
    assert resp.status_code == 403

    viewer_token = _login(client, "viewer@acme.example.com", seeded["viewer_password"])
    resp = client.get("/api/v1/billing/plan", headers=_hdr(viewer_token))
    assert resp.status_code == 200


# ---- Cross-tenant isolation --------------------------------------------


async def test_rollups_isolated_between_tenants(
    session_factory: Any,
    seeded: dict[str, Any],
) -> None:
    """Traffic in tenant B must not surface under tenant A's rollup."""

    from utl_shared.models import Company
    from utl_shared.models.enums import CompanyStatus

    async with session_factory() as session:
        other = Company(slug="rollup-other", name="Rollup Other", status=CompanyStatus.ACTIVE)
        session.add(other)
        await session.commit()

    await _seed_traffic(session_factory, other.id, inbound=99, outbound=99)
    async with TenantSession(session_factory, other.id) as session:
        await refresh_daily_rollup(session, other.id)

    async with session_factory() as session:
        rows_a = (
            await session.scalars(
                select(UsageDailyRollup).where(
                    UsageDailyRollup.company_id == seeded["company_id"]
                )
            )
        ).all()
    assert rows_a == []


# ---- date coverage --------------------------------------------------------


def test_effective_period_bounds_last_day_of_month() -> None:
    """Sanity: February on a non-leap year covers day 1..28."""

    from app.billing.invoice_service import _period_bounds

    start, end = _period_bounds("2027-02")
    assert start == date(2027, 2, 1)
    assert end == date(2027, 2, 28)
