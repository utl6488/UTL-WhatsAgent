"""FastAPI application entry point.

Startup responsibilities are intentionally minimal in Phase 3: configure structured
logging, mount the auth router, expose `/healthz` and `/readyz`. Redis/RabbitMQ/Qdrant
integrations arrive in later phases.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from utl_shared.observability import configure_logging, get_logger

from app.api.v1.ai.router import router as ai_router
from app.api.v1.auth.router import router as auth_router
from app.api.v1.companies.router import router as companies_router
from app.api.v1.conversations.router import router as conversations_router
from app.api.v1.kb.router import router as kb_router
from app.api.v1.permissions.router import router as permissions_router
from app.api.v1.prompts.router import router as prompts_router
from app.api.v1.roles.router import router as roles_router
from app.api.v1.users.router import invites_router
from app.api.v1.users.router import router as users_router
from app.api.v1.whatsapp.router import router as whatsapp_router
from app.core.settings import get_settings

_log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(service_name=settings.shared.service_name, level=settings.shared.log_level)
    _log.info(
        "api.startup",
        env=settings.shared.app_env.value,
        api_port=settings.api_port,
        jwt_algorithm=settings.jwt_algorithm,
    )
    yield
    _log.info("api.shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="UTL-WhatsAgent API",
        version="0.4.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(companies_router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(invites_router, prefix="/api/v1")
    app.include_router(roles_router, prefix="/api/v1")
    app.include_router(permissions_router, prefix="/api/v1")
    app.include_router(whatsapp_router, prefix="/api/v1")
    app.include_router(conversations_router, prefix="/api/v1")
    app.include_router(kb_router, prefix="/api/v1")
    app.include_router(ai_router, prefix="/api/v1")
    app.include_router(prompts_router, prefix="/api/v1")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> dict[str, str]:
        # Real dependency probes land in Phase 5+; for now the app is ready iff it's up.
        return {"status": "ready"}

    return app


app = create_app()


__all__ = ["app", "create_app"]
