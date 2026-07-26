"""seed system roles, permissions, role_permissions, default billing plans

Revision ID: 0002_seed_reference_data
Revises: 0001_initial_schema
Create Date: 2026-07-26 00:00:01

Idempotent: every INSERT is `ON CONFLICT DO NOTHING`. Safe to re-run on partially seeded
databases (e.g. after a manual role tweak in staging).

Seed set is derived from PLAN §9.2 (RBAC matrix). System roles have `company_id = NULL`;
the auth service copies-or-references them when a new tenant is created.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_seed_reference_data"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# (code, description)
PERMISSIONS: list[tuple[str, str]] = [
    ("company:read", "Read company settings"),
    ("company:update", "Update company settings"),
    ("user:read", "List and read users"),
    ("user:invite", "Invite users to the tenant"),
    ("user:update", "Update or deactivate users"),
    ("role:manage", "Create, modify, and delete roles"),
    ("permission:read", "List available permissions"),
    ("kb:read", "Read knowledge-base documents and chunks"),
    ("kb:write", "Upload, update, and delete knowledge-base documents"),
    ("prompt:read", "Read prompt registry"),
    ("prompt:manage", "Create and publish prompt versions"),
    ("ai-config:read", "Read AI configuration"),
    ("ai-config:manage", "Update AI configuration (providers, budgets, thresholds)"),
    ("conversation:read", "List and read conversations and messages"),
    ("conversation:reply", "Send agent messages in conversations"),
    ("conversation:handoff", "Trigger or release human handoff"),
    ("analytics:read", "View analytics dashboards"),
    ("billing:read", "View billing plan, usage, and invoices"),
    ("billing:manage", "Change billing plan and payment methods"),
    ("audit:read", "View audit logs"),
    ("whatsapp:manage", "Register and manage WhatsApp accounts"),
]

# Map system role -> set of permission codes.
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "owner": [code for code, _ in PERMISSIONS],
    "admin": [
        "company:read",
        "company:update",
        "user:read",
        "user:invite",
        "user:update",
        "role:manage",
        "permission:read",
        "kb:read",
        "kb:write",
        "prompt:read",
        "prompt:manage",
        "ai-config:read",
        "ai-config:manage",
        "conversation:read",
        "conversation:reply",
        "conversation:handoff",
        "analytics:read",
        "billing:read",
        "audit:read",
        "whatsapp:manage",
    ],
    "agent": [
        "user:read",
        "kb:read",
        "prompt:read",
        "ai-config:read",
        "conversation:read",
        "conversation:reply",
        "conversation:handoff",
        "analytics:read",
    ],
    "viewer": [
        "kb:read",
        "prompt:read",
        "ai-config:read",
        "conversation:read",
        "analytics:read",
        "billing:read",
    ],
}

ROLE_DESCRIPTIONS: dict[str, str] = {
    "owner": "Full control including billing.",
    "admin": "Tenant administrator (no billing).",
    "agent": "Front-line agent handling handoff conversations.",
    "viewer": "Read-only access to conversations and analytics.",
}

# (code, name, price_usd_month, limits_json, features_json)
BILLING_PLANS: list[tuple[str, str, str, str, str]] = [
    (
        "free",
        "Free",
        "0",
        '{"api_rpm": 60, "conversations_month": 500, "budget_daily_usd": 1, "budget_monthly_usd": 20}',
        '{"semantic_cache": true, "human_handoff": false, "custom_prompts": false}',
    ),
    (
        "starter",
        "Starter",
        "49",
        '{"api_rpm": 300, "conversations_month": 5000, "budget_daily_usd": 10, "budget_monthly_usd": 200}',
        '{"semantic_cache": true, "human_handoff": true, "custom_prompts": true}',
    ),
    (
        "growth",
        "Growth",
        "199",
        '{"api_rpm": 1200, "conversations_month": 50000, "budget_daily_usd": 50, "budget_monthly_usd": 1000}',
        '{"semantic_cache": true, "human_handoff": true, "custom_prompts": true, "priority_support": true}',
    ),
    (
        "enterprise",
        "Enterprise",
        "999",
        '{"api_rpm": 6000, "conversations_month": 500000, "budget_daily_usd": 500, "budget_monthly_usd": 10000}',
        '{"semantic_cache": true, "human_handoff": true, "custom_prompts": true, "priority_support": true, "sso": true, "dedicated_infra": true}',
    ),
]


def _pg_literal(value: str) -> str:
    """Safely escape a string for embedding in a Postgres SQL literal."""

    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    for code, description in PERMISSIONS:
        op.execute(
            sa.text(
                "INSERT INTO permissions (code, description) "
                f"VALUES ({_pg_literal(code)}, {_pg_literal(description)}) "
                "ON CONFLICT (code) DO NOTHING"
            )
        )

    for role_name, perms in ROLE_PERMISSIONS.items():
        op.execute(
            sa.text(
                "INSERT INTO roles (company_id, name, description, is_system) "
                "VALUES (NULL, "
                f"{_pg_literal(role_name)}, {_pg_literal(ROLE_DESCRIPTIONS[role_name])}, TRUE) "
                "ON CONFLICT DO NOTHING"
            )
        )
        for perm_code in perms:
            op.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r, permissions p "
                    f"WHERE r.name = {_pg_literal(role_name)} AND r.company_id IS NULL "
                    f"AND p.code = {_pg_literal(perm_code)} "
                    "ON CONFLICT DO NOTHING"
                )
            )

    for code, name, price, limits_json, features_json in BILLING_PLANS:
        op.execute(
            sa.text(
                "INSERT INTO billing_plans (code, name, price_usd_month, limits, features) "
                "VALUES ("
                f"{_pg_literal(code)}, "
                f"{_pg_literal(name)}, "
                f"{price}, "
                f"{_pg_literal(limits_json)}::jsonb, "
                f"{_pg_literal(features_json)}::jsonb"
                ") "
                "ON CONFLICT (code) DO NOTHING"
            )
        )


def downgrade() -> None:
    role_names = ",".join(_pg_literal(n) for n in ROLE_PERMISSIONS)
    plan_codes = ",".join(_pg_literal(c) for c, *_ in BILLING_PLANS)
    perm_codes = ",".join(_pg_literal(c) for c, _ in PERMISSIONS)

    op.execute(sa.text(f"DELETE FROM billing_plans WHERE code IN ({plan_codes})"))
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE role_id IN "
            f"(SELECT id FROM roles WHERE company_id IS NULL AND name IN ({role_names}))"
        )
    )
    op.execute(
        sa.text(f"DELETE FROM roles WHERE company_id IS NULL AND name IN ({role_names})")
    )
    op.execute(sa.text(f"DELETE FROM permissions WHERE code IN ({perm_codes})"))
