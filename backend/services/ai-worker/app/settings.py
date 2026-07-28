"""ai-worker service settings.

Extends `BaseServiceSettings` with knobs the worker owns: prefetch, conversation-lock
TTL, and message routing config. Later phases (LLM router, cost tracking) attach here.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import SettingsConfigDict
from utl_shared.config.settings import BaseServiceSettings

_MODEL_CONFIG = SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    extra="ignore",
    case_sensitive=False,
)


class WorkerSettings(BaseServiceSettings):
    model_config = _MODEL_CONFIG

    worker_concurrency: int = Field(default=4, alias="WORKER_CONCURRENCY")
    worker_prefetch: int = Field(default=16, alias="WORKER_PREFETCH")

    inbound_queue: str = Field(default="whatsapp.inbound.ai", alias="INBOUND_QUEUE")
    status_queue: str = Field(default="whatsapp.status", alias="STATUS_QUEUE")
    inbound_exchange: str = Field(default="whatsapp.inbound", alias="INBOUND_EXCHANGE")
    outbound_exchange: str = Field(default="whatsapp.outbound", alias="OUTBOUND_EXCHANGE")

    conversation_lock_ttl_seconds: int = Field(default=30, alias="CONVERSATION_LOCK_TTL_SECONDS")
    conversation_lock_wait_ms: int = Field(default=250, alias="CONVERSATION_LOCK_WAIT_MS")
    conversation_lock_max_wait_ms: int = Field(default=5_000, alias="CONVERSATION_LOCK_MAX_WAIT_MS")

    # Phase 8 — LLM + embedding config. `LLM_PROVIDER=echo` is the escape hatch for
    # dev/staging without API keys; production sets it to `litellm`.
    llm_provider: str = Field(default="echo", alias="LLM_PROVIDER")
    litellm_api_base: str | None = Field(default=None, alias="LITELLM_API_BASE")
    embedding_dims: int = Field(default=1536, alias="EMBEDDING_DIMS")

    # Phase 13 observability toggles. `enable_otel` bootstraps the tracer/meter
    # providers + auto-instruments aio-pika/asyncpg/redis; `enable_metrics` starts a
    # tiny aiohttp side-car exposing `/metrics` on port 9464 (per prometheus.yml).
    enable_otel: bool = Field(default=False, alias="ENABLE_OTEL")
    enable_metrics: bool = Field(default=False, alias="ENABLE_METRICS")
    metrics_port: int = Field(default=9464, alias="METRICS_PORT")


@lru_cache(maxsize=1)
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()


__all__ = ["WorkerSettings", "get_worker_settings"]
