"""TenantSession row-level scoping test.

Uses an aiosqlite in-memory database with a *test-only* model that inherits
`TenantMixin`. The mechanism under test — `do_orm_execute` + `with_loader_criteria` —
is dialect-agnostic, so this test does not need a Postgres container to be meaningful.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy import String, select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.db.engine import build_session_factory
from utl_shared.db.session import SystemSession, TenantScopeError, TenantSession
from utl_shared.models.base import Base, TenantMixin


class Widget(Base, TenantMixin):
    """Minimal tenant-scoped row used only for this test module."""

    __tablename__ = "test_widgets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(255))


@pytest.fixture
async def session_factory() -> Any:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Widget.__table__.create(sync_conn))
    factory = build_session_factory(engine)

    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()

    async with SystemSession(factory) as session:
        session.add(Widget(id="a1", company_id=tenant_a, label="alpha-1"))
        session.add(Widget(id="a2", company_id=tenant_a, label="alpha-2"))
        session.add(Widget(id="b1", company_id=tenant_b, label="beta-1"))

    yield factory, tenant_a, tenant_b

    await engine.dispose()


async def test_tenant_session_scopes_reads(session_factory: Any) -> None:
    factory, tenant_a, tenant_b = session_factory

    async with TenantSession(factory, tenant_a) as session:
        rows = (await session.scalars(select(Widget))).all()
    labels = sorted(row.label for row in rows)
    assert labels == ["alpha-1", "alpha-2"]

    async with TenantSession(factory, tenant_b) as session:
        rows = (await session.scalars(select(Widget))).all()
    labels = sorted(row.label for row in rows)
    assert labels == ["beta-1"]


async def test_cross_tenant_read_returns_empty(session_factory: Any) -> None:
    """A tenant that owns no rows must see zero rows, even if the underlying table has data."""

    factory, _tenant_a, _tenant_b = session_factory
    outsider = uuid.uuid4()

    async with TenantSession(factory, outsider) as session:
        rows = (await session.scalars(select(Widget))).all()
    assert rows == []


async def test_system_session_sees_everything(session_factory: Any) -> None:
    """SystemSession bypasses the filter — used by admin/background jobs."""

    factory, _tenant_a, _tenant_b = session_factory

    async with SystemSession(factory) as session:
        rows = (await session.scalars(select(Widget))).all()
    assert len(rows) == 3


async def test_tenant_session_autofills_company_id_on_insert(session_factory: Any) -> None:
    """New TenantMixin rows created without company_id inherit the session's scope."""

    factory, tenant_a, _tenant_b = session_factory

    async with TenantSession(factory, tenant_a) as session:
        session.add(Widget(id="a3", label="alpha-3"))  # company_id omitted

    async with SystemSession(factory) as session:
        row = (await session.scalars(select(Widget).where(Widget.id == "a3"))).one()
    assert row.company_id == tenant_a


async def test_skip_tenant_filter_execution_option(session_factory: Any) -> None:
    """Explicit escape hatch: statements marked skip_tenant_filter bypass the filter."""

    factory, tenant_a, _tenant_b = session_factory

    async with TenantSession(factory, tenant_a) as session:
        stmt = select(Widget).execution_options(skip_tenant_filter=True)
        rows = (await session.scalars(stmt)).all()
    assert len(rows) == 3


def test_tenant_session_requires_company_id() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = build_session_factory(engine)

    with pytest.raises(TenantScopeError):
        TenantSession(factory, None)  # type: ignore[arg-type]
