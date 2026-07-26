"""Process-wide async engine + session factory for the API.

Thin wrapper over `utl_shared.db.engine` — the shared helpers are already env-driven,
this module just memoizes a factory so FastAPI dependencies don't rebuild it per request.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.db.engine import build_session_factory, get_engine


@lru_cache(maxsize=1)
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return build_session_factory(get_engine())


__all__ = ["get_session_factory"]
