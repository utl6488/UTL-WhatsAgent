"""Sanity tests for the settings loader."""

from __future__ import annotations

import pytest

from utl_shared.config import (
    EnvSecretsProvider,
    SharedSettings,
    build_secrets_provider,
    get_shared_settings,
)
from utl_shared.config.settings import AppEnv, BaseServiceSettings, LogLevel


def test_shared_settings_defaults() -> None:
    settings = SharedSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.app_env is AppEnv.LOCAL
    assert settings.log_level is LogLevel.INFO
    assert settings.service_name == "utl-service"


def test_shared_settings_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("SERVICE_NAME", "api")
    settings = SharedSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.app_env is AppEnv.PROD
    assert settings.log_level is LogLevel.DEBUG
    assert settings.service_name == "api"


def test_get_shared_settings_is_cached() -> None:
    get_shared_settings.cache_clear()
    a = get_shared_settings()
    b = get_shared_settings()
    assert a is b


def test_base_service_settings_composes_blocks() -> None:
    settings = BaseServiceSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.shared.app_env is AppEnv.LOCAL
    assert settings.datastores.database_url.startswith("postgresql+asyncpg://")
    assert settings.object_store.bucket == "utl-media"
    assert settings.observability.otel_exporter_otlp_endpoint.startswith("http://")


def test_build_secrets_provider_env() -> None:
    provider = build_secrets_provider("env")
    assert isinstance(provider, EnvSecretsProvider)


def test_build_secrets_provider_vault_requires_creds() -> None:
    with pytest.raises(ValueError):
        build_secrets_provider("vault")


def test_build_secrets_provider_unknown() -> None:
    with pytest.raises(ValueError):
        build_secrets_provider("aws")
