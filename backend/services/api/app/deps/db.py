"""Tenant-scoped session dependency.

Distinct from `get_system_session` (in `app.deps.services`) which is unscoped and
used only by cross-tenant endpoints like `/auth/login`. All tenant-facing routes use
`get_tenant_session`, which wraps `TenantSession` around the caller's `company_id`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.db.session import TenantSession

from app.db.engine import get_session_factory
from app.deps.auth import AuthenticatedUser, get_current_user


async def get_tenant_session(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with TenantSession(factory, user.company_id) as session:
        yield session


__all__ = ["get_tenant_session"]
