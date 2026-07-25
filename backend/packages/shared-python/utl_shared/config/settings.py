"""Environment-driven settings shared across services.

Every service subclasses `BaseServiceSettings` (which composes the shared blocks) and
adds service-specific fields. Env resolution order is: process env > `.env` file in the
current working directory > defaults. See `backend/PLAN.md` §14 for the canonical env-var
catalog.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnv(StrEnum):
    LOCAL = "local"
    DEV = "dev"
    STAGING = "staging"
    PROD = "prod"
    TEST = "test"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


_MODEL_CONFIG = SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    extra="ignore",
    case_sensitive=False,
)


class DatastoreSettings(BaseSettings):
    """Postgres / Redis / RabbitMQ / Qdrant connection strings."""

    model_config = _MODEL_CONFIG

    database_url: str = Field(
        default="postgresql+asyncpg://utl:utl@localhost:5432/utl",
        alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=10, alias="DATABASE_POOL_SIZE")
    database_pool_max_overflow: int = Field(default=20, alias="DATABASE_POOL_MAX_OVERFLOW")

    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    redis_pool_size: int = Field(default=20, alias="REDIS_POOL_SIZE")

    rabbitmq_url: str = Field(default="amqp://guest:guest@localhost:5672/", alias="RABBITMQ_URL")
    rabbitmq_prefetch: int = Field(default=16, alias="RABBITMQ_PREFETCH")

    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    qdrant_api_key: SecretStr | None = Field(default=None, alias="QDRANT_API_KEY")


class ObjectStoreSettings(BaseSettings):
    """S3-compatible object storage (MinIO in dev, S3 in prod)."""

    model_config = _MODEL_CONFIG

    endpoint: str = Field(default="http://localhost:9000", alias="OBJECT_STORE_ENDPOINT")
    bucket: str = Field(default="utl-media", alias="OBJECT_STORE_BUCKET")
    access_key: SecretStr = Field(default=SecretStr("minioadmin"), alias="OBJECT_STORE_ACCESS_KEY")
    secret_key: SecretStr = Field(default=SecretStr("minioadmin"), alias="OBJECT_STORE_SECRET_KEY")
    region: str = Field(default="us-east-1", alias="OBJECT_STORE_REGION")


class ObservabilitySettings(BaseSettings):
    """OpenTelemetry / Sentry / logging destinations."""

    model_config = _MODEL_CONFIG

    otel_exporter_otlp_endpoint: str = Field(
        default="http://localhost:4318", alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )
    otel_service_name: str | None = Field(default=None, alias="OTEL_SERVICE_NAME")
    otel_traces_sample_ratio: float = Field(default=1.0, alias="OTEL_TRACES_SAMPLE_RATIO")
    sentry_dsn: SecretStr | None = Field(default=None, alias="SENTRY_DSN")


class SharedSettings(BaseSettings):
    """Env vars used by every service regardless of role."""

    model_config = _MODEL_CONFIG

    app_env: AppEnv = Field(default=AppEnv.LOCAL, alias="APP_ENV")
    log_level: LogLevel = Field(default=LogLevel.INFO, alias="LOG_LEVEL")
    service_name: str = Field(default="utl-service", alias="SERVICE_NAME")
    secrets_provider: Literal["env", "vault"] = Field(default="env", alias="SECRETS_PROVIDER")
    vault_addr: str | None = Field(default=None, alias="VAULT_ADDR")
    vault_token: SecretStr | None = Field(default=None, alias="VAULT_TOKEN")
    encryption_key_id: str | None = Field(default=None, alias="ENCRYPTION_KEY_ID")


class BaseServiceSettings(BaseSettings):
    """Convenience aggregate that services can subclass.

    Example:
        class ApiSettings(BaseServiceSettings):
            api_port: int = Field(default=8000, alias="API_PORT")
    """

    model_config = _MODEL_CONFIG

    shared: SharedSettings = Field(default_factory=SharedSettings)
    datastores: DatastoreSettings = Field(default_factory=DatastoreSettings)
    object_store: ObjectStoreSettings = Field(default_factory=ObjectStoreSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)


@lru_cache(maxsize=1)
def get_shared_settings() -> SharedSettings:
    """Return a process-wide cached `SharedSettings` instance."""

    return SharedSettings()
