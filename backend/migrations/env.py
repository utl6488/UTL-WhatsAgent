"""Alembic environment for UTL-WhatsAgent.

- Reads the DB URL from `DATABASE_URL` (via `utl_shared.config`) rather than alembic.ini.
- Runs migrations through an async engine — asyncpg for prod, still works against a
  scratch DB in tests.
- Wraps every upgrade in a Postgres advisory lock so multiple api replicas cannot race
  each other during a rolling deploy (PLAN §4.2).
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# Importing the models package registers every ORM class on Base.metadata so autogenerate
# can diff the target schema.
from utl_shared.config.settings import DatastoreSettings
from utl_shared.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Advisory lock namespace: PLAN §4.2 fixes this to 742001 so concurrent api replicas
# serialize their startup migrations.
_ADVISORY_LOCK_ID = 742_001


def _get_url() -> str:
    """Resolve the DB URL: env override wins, else DatastoreSettings default."""

    override = config.get_main_option("sqlalchemy.url")
    # alembic.ini ships a placeholder driver://...; anything else is a real override.
    if override and not override.startswith("driver://"):
        return override
    return DatastoreSettings().database_url


def run_migrations_offline() -> None:
    """Emit SQL to stdout instead of running against a live connection."""

    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    # `xact_lock` releases automatically on commit/rollback — no separate unlock call,
    # which also means we don't accidentally open a second, competing transaction outside
    # alembic's `begin_transaction()` block.
    with context.begin_transaction():
        connection.execute(text(f"SELECT pg_advisory_xact_lock({_ADVISORY_LOCK_ID})"))
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations through an async engine."""

    engine = create_async_engine(_get_url(), poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_do_run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
