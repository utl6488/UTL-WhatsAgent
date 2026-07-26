"""Tenant-aware SQLAlchemy session.

Design (PLAN §4.5): shared database + shared schema + row-level `company_id` filter
attached via `with_loader_criteria` to every emitted SELECT that touches a
`TenantMixin` subclass. Cross-tenant reads through this session are impossible; the
escape hatch is `SystemSession`, used by superuser admin endpoints and background
jobs (e.g. Alembic migrations, cross-tenant analytics).

Usage:

    async with TenantSession(session_factory, company_id) as session:
        rows = await session.scalars(select(User))  # implicitly scoped

    async with SystemSession(session_factory) as session:
        rows = await session.scalars(select(Company))  # no scope
"""

from __future__ import annotations

import uuid
from types import TracebackType
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import ORMExecuteState, with_loader_criteria

from utl_shared.models.base import TenantMixin


class TenantScopeError(RuntimeError):
    """Raised when a TenantSession is used without a `company_id`."""


def _install_tenant_filter(session: AsyncSession, company_id: uuid.UUID) -> None:
    """Attach a `do_orm_execute` listener that scopes SELECTs on TenantMixin models.

    The listener is bound to *this session instance only* — other sessions on the same
    engine are unaffected. Statements marked with `execution_options(skip_tenant_filter=True)`
    are exempt so admin flows can opt out explicitly.
    """

    sync_session = session.sync_session

    @event.listens_for(sync_session, "do_orm_execute")
    def _apply_tenant_filter(orm_state: ORMExecuteState) -> None:
        if not orm_state.is_select:
            return
        if orm_state.execution_options.get("skip_tenant_filter"):
            return
        orm_state.statement = orm_state.statement.options(
            with_loader_criteria(
                TenantMixin,
                lambda cls: cls.company_id == company_id,
                include_aliases=True,
            )
        )


class TenantSession:
    """Async context manager yielding an AsyncSession scoped to `company_id`.

    On every INSERT of a `TenantMixin` instance, the `company_id` is auto-populated
    if the caller left it unset — this both guarantees isolation on writes and
    lets service code omit the field in factories.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        company_id: uuid.UUID,
    ) -> None:
        if company_id is None:
            raise TenantScopeError("TenantSession requires a non-null company_id")
        self._factory = session_factory
        self._company_id = company_id
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> AsyncSession:
        session = self._factory()
        _install_tenant_filter(session, self._company_id)

        # Stamp company_id on any tenant-owned row about to be flushed.
        @event.listens_for(session.sync_session, "before_flush")
        def _stamp_company_id(sync_session: Any, flush_context: Any, instances: Any) -> None:
            for obj in sync_session.new:
                if isinstance(obj, TenantMixin) and getattr(obj, "company_id", None) is None:
                    obj.company_id = self._company_id

        self._session = session
        return session

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        assert self._session is not None
        try:
            if exc is None:
                await self._session.commit()
            else:
                await self._session.rollback()
        finally:
            await self._session.close()
            self._session = None


class SystemSession:
    """Un-scoped async session for platform admin & background jobs.

    Explicit by name so cross-tenant reads are auditable in code review.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> AsyncSession:
        self._session = self._factory()
        return self._session

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        assert self._session is not None
        try:
            if exc is None:
                await self._session.commit()
            else:
                await self._session.rollback()
        finally:
            await self._session.close()
            self._session = None


__all__ = ["SystemSession", "TenantScopeError", "TenantSession"]
