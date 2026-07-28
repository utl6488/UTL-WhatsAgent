"""Phase 13 — /metrics ASGI mount serves Prometheus text-exposition."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def metrics_client(monkeypatch: pytest.MonkeyPatch, session_factory: Any) -> Iterator[TestClient]:
    """create_app() with ENABLE_METRICS=1 (via monkey-patched settings)."""

    from app.core import settings as _settings_module
    from app.db import engine as _db_engine_module
    from app.deps import db as _deps_db_module

    # Flip the enable_metrics flag on a fresh settings instance so we don't leak into
    # other tests via the lru_cache.
    settings = _settings_module.get_settings()
    monkeypatch.setattr(settings, "enable_metrics", True)
    monkeypatch.setattr(_db_engine_module, "get_session_factory", lambda: session_factory)
    monkeypatch.setattr(_deps_db_module, "get_session_factory", lambda: session_factory)

    app = create_app()
    with TestClient(app) as client:
        yield client


def test_metrics_endpoint_exposes_prometheus_text_format(
    metrics_client: TestClient,
) -> None:
    resp = metrics_client.get("/metrics")
    assert resp.status_code == 200
    # Content-Type on the Prometheus exposition is `text/plain; version=0.0.4; charset=utf-8`
    assert resp.headers["content-type"].startswith("text/plain")
    body = resp.text
    # Default `prometheus_client` process collectors are always present.
    assert "# HELP" in body
    assert any(
        line.startswith("python_gc_") or line.startswith("process_")
        for line in body.splitlines()
    )


def test_metrics_endpoint_absent_without_flag(
    monkeypatch: pytest.MonkeyPatch,
    session_factory: Any,
) -> None:
    """The default (test) config leaves /metrics off — 404 confirms the gate."""

    from app.db import engine as _db_engine_module
    from app.deps import db as _deps_db_module

    monkeypatch.setattr(_db_engine_module, "get_session_factory", lambda: session_factory)
    monkeypatch.setattr(_deps_db_module, "get_session_factory", lambda: session_factory)

    app = create_app()
    with TestClient(app) as client:
        assert client.get("/metrics").status_code == 404
