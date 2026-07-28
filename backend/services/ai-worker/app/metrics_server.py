"""Tiny aiohttp side-car exposing `/metrics` for Prometheus.

The worker process is a consumer, not a web app, so it doesn't have a native HTTP
surface. This module provides one — a single `/metrics` route on port 9464 (matches
`infra/prometheus/prometheus.yml`). The lifecycle is owned by the entrypoint: start
on `_run()` bootstrap, stop before we tear down the AMQP connection.
"""

from __future__ import annotations

from typing import Any

from aiohttp import web
from utl_shared.observability import get_logger

_log = get_logger(__name__)


async def _metrics_handler(_request: web.Request) -> web.Response:
    """Serve Prometheus text-exposition off the default client registry.

    The OTel `PrometheusMetricReader` (installed by `configure_otel`) registers a
    collector on `prometheus_client.REGISTRY`, so scraping REGISTRY yields both
    OTel-derived metrics AND the default `process_*`/`python_gc_*` collectors.
    """

    try:
        from prometheus_client import (
            CONTENT_TYPE_LATEST,
            REGISTRY,
            generate_latest,
        )
    except ImportError:
        return web.Response(status=503, text="prometheus_client not installed")

    payload = generate_latest(REGISTRY)
    return web.Response(body=payload, content_type=CONTENT_TYPE_LATEST.split(";")[0])


async def _health_handler(_request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


def build_metrics_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/metrics", _metrics_handler)
    app.router.add_get("/healthz", _health_handler)
    return app


class MetricsServer:
    """Idempotent start/stop wrapper the entrypoint owns."""

    def __init__(self, port: int, host: str = "0.0.0.0") -> None:
        self._port = port
        self._host = host
        self._runner: web.AppRunner | None = None
        self._site: Any | None = None

    async def start(self) -> None:
        if self._runner is not None:
            return
        app = build_metrics_app()
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, host=self._host, port=self._port)
        await self._site.start()
        _log.info("metrics_server.start", host=self._host, port=self._port)

    async def stop(self) -> None:
        if self._runner is None:
            return
        try:
            await self._runner.cleanup()
        finally:
            self._runner = None
            self._site = None
            _log.info("metrics_server.stop")


__all__ = ["MetricsServer", "build_metrics_app"]
