"""FastAPI service settings.

Extends `utl_shared.config.BaseServiceSettings` with auth-specific knobs (JWT keys,
TTLs, password hashing parameters, CORS, invite TTL). Values come from process env,
falling back to safe local-dev defaults.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict
from utl_shared.config.settings import BaseServiceSettings

_MODEL_CONFIG = SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    extra="ignore",
    case_sensitive=False,
)


class ApiSettings(BaseServiceSettings):
    """Composed service settings for the FastAPI app."""

    model_config = _MODEL_CONFIG

    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")
    api_workers: int = Field(default=1, alias="API_WORKERS")

    jwt_secret: SecretStr = Field(
        default=SecretStr("change-me-in-prod-please-really"), alias="JWT_SECRET"
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_issuer: str = Field(default="utl-whatsagent", alias="JWT_ISSUER")
    jwt_access_ttl_seconds: int = Field(default=15 * 60, alias="JWT_ACCESS_TTL_SECONDS")
    jwt_refresh_ttl_seconds: int = Field(default=30 * 24 * 60 * 60, alias="JWT_REFRESH_TTL_SECONDS")

    password_hash_time_cost: int = Field(default=3, alias="PASSWORD_HASH_TIME_COST")
    password_hash_memory_cost: int = Field(default=64 * 1024, alias="PASSWORD_HASH_MEMORY_COST")
    password_hash_parallelism: int = Field(default=2, alias="PASSWORD_HASH_PARALLELISM")

    cors_allowed_origins: str = Field(default="http://localhost:3000", alias="CORS_ALLOWED_ORIGINS")

    # KEK for at-rest encryption of stored secrets (e.g. WhatsApp access tokens).
    # Dev default is intentionally weak; production must pass a strong random KEK via
    # the secrets provider.
    token_encryption_key: SecretStr = Field(
        default=SecretStr("dev-only-not-secure-please-rotate-in-prod"),
        alias="TOKEN_ENCRYPTION_KEY",
    )

    # KB pipeline: embedding dimensionality + max in-flight uploads. LiteLLM/OpenAI
    # `text-embedding-3-small` is 1536 dims; keep this aligned with worker settings.
    embedding_dims: int = Field(default=1536, alias="EMBEDDING_DIMS")
    kb_upload_max_bytes: int = Field(default=25 * 1024 * 1024, alias="KB_UPLOAD_MAX_BYTES")

    invite_token_ttl_hours: int = Field(default=72, alias="INVITE_TOKEN_TTL_HOURS")
    password_reset_token_ttl_hours: int = Field(default=1, alias="PASSWORD_RESET_TOKEN_TTL_HOURS")
    # Where the reset-password page lives on the frontend. The full link is built as
    # `f"{password_reset_url_base}?token={token}"`. Points at the local Next.js dev
    # server by default; production overrides via env.
    password_reset_url_base: str = Field(
        default="http://localhost:3000/reset-password",
        alias="PASSWORD_RESET_URL_BASE",
    )
    smtp_url: str | None = Field(default=None, alias="SMTP_URL")
    smtp_from: str = Field(default="noreply@utl-whatsagent.local", alias="SMTP_FROM")
    public_base_url: str = Field(default="http://localhost:8000", alias="PUBLIC_BASE_URL")

    # Phase 12: rollup + invoice + partition-roll jobs run in-process via APScheduler.
    # Off by default so unit tests + one-shot CLI invocations don't spawn a background
    # thread; enabled explicitly in dev/staging/prod compose files.
    enable_scheduler: bool = Field(default=False, alias="ENABLE_SCHEDULER")
    # Per-tenant rpm enforcement (Phase 12). Off by default so tests don't need Redis;
    # compose files flip it on. Falls open (log-and-allow) if Redis is unreachable.
    enable_rate_limit: bool = Field(default=False, alias="ENABLE_RATE_LIMIT")

    # Wire the Redis-backed reply + notification buses at lifespan start. Off by
    # default so unit tests keep using the in-process InMemory* impls. In prod this
    # is what lets the SSE stream survive multiple api pods — every publisher
    # writes to one Redis channel, every SSE subscriber reads from it.
    enable_realtime_bus: bool = Field(default=False, alias="ENABLE_REALTIME_BUS")

    # QR-code login channel (Baileys / WhatsApp Web multi-device). Off by default;
    # requires the sibling `whatsapp-qr-gateway` service to be running. When off
    # the /whatsapp/accounts/{id}/qr/* endpoints 404 and channel_type=qr_web on
    # POST /accounts is rejected.
    enable_qr_channel: bool = Field(default=False, alias="ENABLE_QR_CHANNEL")

    # Phase 13 observability toggles. `enable_otel` installs the tracer + meter
    # providers + auto-instruments FastAPI/HTTPX/asyncpg/aio-pika/redis; `enable_metrics`
    # mounts `/metrics`. Both off in unit tests to avoid a live OTLP dial-out attempt
    # and a Prometheus asgi app on every TestClient.
    enable_otel: bool = Field(default=False, alias="ENABLE_OTEL")
    enable_metrics: bool = Field(default=False, alias="ENABLE_METRICS")


@lru_cache(maxsize=1)
def get_settings() -> ApiSettings:
    return ApiSettings()


__all__ = ["ApiSettings", "get_settings"]
