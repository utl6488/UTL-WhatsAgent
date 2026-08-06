"""FastAPI application entry point.

Startup responsibilities are intentionally minimal in Phase 3: configure structured
logging, mount the auth router, expose `/healthz` and `/readyz`. Redis/RabbitMQ/Qdrant
integrations arrive in later phases.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from utl_shared.observability import (
    configure_logging,
    configure_otel,
    get_logger,
    init_sentry,
    instrument_fastapi,
    shutdown_otel,
)

from app.api.v1.admin.router import router as admin_router
from app.api.v1.ai.router import router as ai_router
from app.api.v1.analytics.router import router as analytics_router
from app.api.v1.auth.router import router as auth_router
from app.api.v1.billing.router import router as billing_router
from app.api.v1.companies.router import router as companies_router
from app.api.v1.conversations.router import router as conversations_router
from app.api.v1.kb.router import router as kb_router
from app.api.v1.logs.router import router as logs_router
from app.api.v1.notifications.router import router as notifications_router
from app.api.v1.permissions.router import router as permissions_router
from app.api.v1.prompts.router import router as prompts_router
from app.api.v1.roles.router import router as roles_router
from app.api.v1.usage.router import router as usage_router
from app.api.v1.users.router import invites_router
from app.api.v1.users.router import router as users_router
from app.api.v1.whatsapp.qr_router import qr_router as whatsapp_qr_router
from app.api.v1.whatsapp.router import router as whatsapp_router
from app.core.settings import get_settings
from app.db.engine import get_session_factory
from app.deps.services import get_jwt_service
from app.middleware.rate_limit import RateLimitMiddleware
from app.tasks.scheduler import SchedulerRunner

_log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(service_name=settings.shared.service_name, level=settings.shared.log_level)

    if settings.enable_otel:
        configure_otel(
            service_name=settings.shared.service_name,
            resource_attrs={"deployment.environment": settings.shared.app_env.value},
            otlp_endpoint=settings.observability.otel_exporter_otlp_endpoint,
            sample_ratio=settings.observability.otel_traces_sample_ratio,
        )
        instrument_fastapi(app)

    sentry_dsn = (
        settings.observability.sentry_dsn.get_secret_value()
        if settings.observability.sentry_dsn is not None
        else None
    )
    init_sentry(
        service_name=settings.shared.service_name,
        dsn=sentry_dsn,
        environment=settings.shared.app_env.value,
    )

    _log.info(
        "api.startup",
        env=settings.shared.app_env.value,
        api_port=settings.api_port,
        jwt_algorithm=settings.jwt_algorithm,
        scheduler_enabled=settings.enable_scheduler,
        otel_enabled=settings.enable_otel,
        metrics_enabled=settings.enable_metrics,
    )

    scheduler: SchedulerRunner | None = None
    if settings.enable_scheduler:
        scheduler = SchedulerRunner(get_session_factory())
        scheduler.start()

    realtime_redis: Any = None
    if settings.enable_realtime_bus:
        from redis.asyncio import Redis
        from utl_shared.messaging import RedisNotificationBus, RedisQrBus, RedisReplyBus

        from app.realtime import set_notification_bus, set_qr_bus, set_reply_bus

        realtime_redis = Redis.from_url(
            settings.datastores.redis_url, encoding="utf-8", decode_responses=True
        )
        set_reply_bus(RedisReplyBus(realtime_redis))
        set_notification_bus(RedisNotificationBus(realtime_redis))
        set_qr_bus(RedisQrBus(realtime_redis))

    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown()
        if realtime_redis is not None:
            from app.realtime import (
                reset_notification_bus,
                reset_qr_bus,
                reset_reply_bus,
            )

            reset_reply_bus()
            reset_notification_bus()
            reset_qr_bus()
            try:
                await realtime_redis.close()
            except Exception:
                pass
        shutdown_otel()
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

    if settings.enable_rate_limit:
        # Import lazily so unit tests without redis installed don't have to sidestep it.
        from redis.asyncio import Redis

        redis_client = Redis.from_url(
            settings.datastores.redis_url, encoding="utf-8", decode_responses=True
        )
        app.add_middleware(
            RateLimitMiddleware,
            redis=redis_client,
            session_factory=get_session_factory(),
            jwt_service=get_jwt_service(),
        )

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(companies_router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(invites_router, prefix="/api/v1")
    app.include_router(roles_router, prefix="/api/v1")
    app.include_router(permissions_router, prefix="/api/v1")
    app.include_router(whatsapp_router, prefix="/api/v1")
    app.include_router(whatsapp_qr_router, prefix="/api/v1")
    app.include_router(conversations_router, prefix="/api/v1")
    app.include_router(kb_router, prefix="/api/v1")
    app.include_router(ai_router, prefix="/api/v1")
    app.include_router(prompts_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(billing_router, prefix="/api/v1")
    app.include_router(usage_router, prefix="/api/v1")
    app.include_router(logs_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")

    if settings.enable_metrics:
        # Mount Prometheus text-exposition as an ASGI sub-app at /metrics. Backed by
        # the default `prometheus_client.REGISTRY`, which `PrometheusMetricReader`
        # (installed by `configure_otel`) registers OTel-derived metrics into.
        from prometheus_client import make_asgi_app

        app.mount("/metrics", make_asgi_app())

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
