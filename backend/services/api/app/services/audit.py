"""Shared audit-log helper.

Every mutating endpoint drops through `record_audit()`. Kept as a plain function so
callers don't need to construct model rows by hand — and so changes to `AuditLog`
fields (masking, redaction, resource-type validation) land in one place.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import AuditLog


def record_audit(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    """Attach an audit row to the current session. Caller is responsible for commit."""

    row = AuditLog(
        company_id=company_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        audit_metadata=details or {},
        ip=ip,
        user_agent=user_agent,
    )
    session.add(row)
    return row


__all__ = ["record_audit"]
