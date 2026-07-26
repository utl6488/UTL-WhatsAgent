"""SQLAlchemy declarative base + reusable mixins.

Every ORM model in `utl_shared.models` inherits from `Base`. Rows for tenant-owned
entities additionally inherit `TenantMixin` (adds `company_id`), and — depending on
policy — `TimestampMixin` and/or `SoftDeleteMixin`.

Naming convention is registered on the `MetaData` so Alembic autogenerate produces
deterministic constraint names across dev/CI/prod diffs.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, MetaData, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Base(DeclarativeBase):
    """Declarative base with a shared MetaData carrying the naming convention.

    All ORM models across the platform inherit from this exact class so that Alembic
    autogenerate sees a single unified `metadata` object.
    """

    metadata = metadata


class TimestampMixin:
    """Adds server-managed `created_at` and `updated_at` columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class SoftDeleteMixin:
    """Adds a nullable `deleted_at` column.

    The `TenantSession` layer skips soft-deleted rows unless the caller explicitly
    opts in via `include_deleted=True`.
    """

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )


class TenantMixin:
    """Adds a `company_id UUID NOT NULL` column bound to `companies.id`.

    Presence of this mixin is what marks a model as tenant-owned. The `TenantSession`
    filter and the Phase-2 model lint use `issubclass(model, TenantMixin)` as the
    single source of truth.
    """

    # `sa.Uuid` renders as `UUID` on Postgres (equivalent to `PG_UUID`) and falls back to
    # `CHAR(32)` on other dialects — the latter matters for aiosqlite-backed unit tests
    # that exercise TenantSession without needing a live Postgres.
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )


def uuid_pk() -> Mapped[uuid.UUID]:
    """Standard primary-key column.

    Uses SA 2.x generic `Uuid`, which renders as `UUID` on Postgres (matching the
    handwritten Alembic migration DDL) and `CHAR(32)` on other dialects (aiosqlite
    tests). Value generation is Python-side (`uuid.uuid4()`) so the same column works
    across every backend; the migration additionally sets `gen_random_uuid()` as a
    server default so raw-SQL inserts on Postgres also get UUIDs.
    """

    return mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


__all__ = [
    "NAMING_CONVENTION",
    "Base",
    "SoftDeleteMixin",
    "TenantMixin",
    "TimestampMixin",
    "metadata",
    "uuid_pk",
]
