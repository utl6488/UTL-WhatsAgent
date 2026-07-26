"""Dialect-portable column types.

Every model column that historically used a Postgres-specific type (`JSONB`, `INET`)
should route through the helpers here so aiosqlite-backed tests can create the schema
via `Base.metadata.create_all(...)` without hitting `no such type` errors. Production
DDL is unaffected because Alembic migrations hand-write the Postgres-native types.
"""

from __future__ import annotations

from sqlalchemy import JSON, String
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.types import TypeEngine


def jsonb_type() -> TypeEngine[object]:
    """`JSONB` on Postgres, `JSON` on sqlite. Read/write semantics are identical for dicts."""

    return JSONB().with_variant(JSON(), "sqlite")


def inet_type() -> TypeEngine[str]:
    """`INET` on Postgres, `VARCHAR(45)` on sqlite (max IPv6 textual form is 45 chars)."""

    return INET().with_variant(String(45), "sqlite")


__all__ = ["inet_type", "jsonb_type"]
