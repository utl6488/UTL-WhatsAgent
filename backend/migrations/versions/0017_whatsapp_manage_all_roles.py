"""grant whatsapp:manage to agent and viewer roles

Revision ID: 0017_whatsapp_manage_all_roles
Revises: 0016_whatsapp_qr_login
Create Date: 2026-08-07 00:00:00

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0017_whatsapp_manage_all_roles"
down_revision: str | None = "0016_whatsapp_qr_login"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM roles r
        CROSS JOIN permissions p
        WHERE r.name IN ('agent', 'viewer')
          AND r.company_id IS NULL
          AND p.code = 'whatsapp:manage'
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permissions
        WHERE permission_id IN (SELECT id FROM permissions WHERE code = 'whatsapp:manage')
          AND role_id IN (
              SELECT id FROM roles
              WHERE name IN ('agent', 'viewer') AND company_id IS NULL
          )
        """
    )
