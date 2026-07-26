"""Async SQLAlchemy engine + session factory.

One engine per process, memoized. Callers should reach for `get_engine()` (returns the
shared instance) or `create_engine_from_settings()` (fresh instance, mostly for tests
that need to point at a scratch database).
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from utl_shared.config.settings import DatastoreSettings


def create_engine_from_settings(settings: DatastoreSettings) -> AsyncEngine:
    """Build a fresh async engine from a settings block.

    `expire_on_commit=False` is applied at the `sessionmaker` layer, not here.
    """

    return create_async_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_pool_max_overflow,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Return the process-wide cached engine, built from env-driven settings."""

    return create_engine_from_settings(DatastoreSettings())


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Standard session factory: async, no auto-expire, autoflush enabled."""

    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=True,
    )


__all__ = [
    "build_session_factory",
    "create_engine_from_settings",
    "get_engine",
]
