"""system:read permission for superadmin health/metrics/tenants routes

Revision ID: 0015_system_admin_permission
Revises: 0014_usage_alerts
Create Date: 2026-08-06 00:00:03

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0015_system_admin_permission"
down_revision: str | None = "0014_usage_alerts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Insert the permission code idempotently — safe to re-run.
    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        VALUES (gen_random_uuid(), 'system:read', 'View system health, metrics, and cross-tenant status')
        ON CONFLICT (code) DO NOTHING
        """
    )
    # Grant to owner in every existing tenant (system roles have company_id NULL).
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM roles r
        CROSS JOIN permissions p
        WHERE r.name = 'owner'
          AND r.company_id IS NULL
          AND p.code = 'system:read'
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permissions
        WHERE permission_id IN (SELECT id FROM permissions WHERE code = 'system:read')
        """
    )
    op.execute("DELETE FROM permissions WHERE code = 'system:read'")
