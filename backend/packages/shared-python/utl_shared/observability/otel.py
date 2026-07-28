"""OpenTelemetry bootstrap.

One `configure_otel()` call per service, from its lifespan hook. Installs a
`TracerProvider` + `MeterProvider` wired to:

* traces → OTLP/HTTP → the local otel-collector (env `OTEL_EXPORTER_OTLP_ENDPOINT`)
* metrics → the same OTLP HTTP endpoint AND, optionally, an in-process
  `PrometheusMetricReader` whose registry is served by the service's own `/metrics`
  route (see `metrics_registry()` below).

Auto-instrumentation for FastAPI / HTTPX / aio-pika / asyncpg / redis is applied
opportunistically: each `.instrument()` call is guarded by a soft import, so a
service that doesn't ship a given library isn't forced to pull the shim.

The whole module is a no-op if the OpenTelemetry SDK isn't importable — callers can
depend on it unconditionally and the "observability optional" contract holds.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from utl_shared.observability.logging import get_logger

_log = get_logger(__name__)

# Module-level singletons so a second `configure_otel` call is a no-op instead of
# stacking exporters + double-billing traces.
_configured: bool = False
_tracer_provider: Any = None
_meter_provider: Any = None
_prometheus_reader: Any = None


def configure_otel(
    *,
    service_name: str,
    service_version: str = "0.1.0",
    resource_attrs: Mapping[str, str] | None = None,
    otlp_endpoint: str | None = None,
    sample_ratio: float = 1.0,
    enable_prometheus_reader: bool = True,
    auto_instrument: bool = True,
) -> None:
    """Install a process-wide TracerProvider + MeterProvider. Idempotent."""

    global _configured, _tracer_provider, _meter_provider, _prometheus_reader
    if _configured:
        _log.debug("otel.configure.skipped_already_configured")
        return

    try:
        from opentelemetry import metrics, trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import (
            PeriodicExportingMetricReader,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
    except ImportError as exc:
        _log.warning("otel.configure.sdk_unavailable", error=str(exc))
        return

    attrs: dict[str, Any] = {
        "service.name": service_name,
        "service.version": service_version,
    }
    if resource_attrs:
        attrs.update(resource_attrs)
    resource = Resource.create(attrs)

    tracer_provider = TracerProvider(
        resource=resource, sampler=TraceIdRatioBased(sample_ratio)
    )
    span_exporter_kwargs: dict[str, Any] = {}
    if otlp_endpoint:
        # OTLP HTTP wants the full traces path; the endpoint we're passed is the
        # collector root ("http://otel-collector:4318").
        span_exporter_kwargs["endpoint"] = f"{otlp_endpoint.rstrip('/')}/v1/traces"
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(**span_exporter_kwargs))
    )
    trace.set_tracer_provider(tracer_provider)

    metric_readers: list[Any] = []
    if enable_prometheus_reader:
        try:
            from opentelemetry.exporter.prometheus import (
                PrometheusMetricReader,
            )

            _prometheus_reader = PrometheusMetricReader()
            metric_readers.append(_prometheus_reader)
        except ImportError:
            _log.warning("otel.configure.prometheus_reader_unavailable")

    # OTLP metrics too — some deployments prefer Prometheus, some prefer the
    # collector. Emit both so operators can pick.
    try:
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
            OTLPMetricExporter,
        )

        otlp_metric_kwargs: dict[str, Any] = {}
        if otlp_endpoint:
            otlp_metric_kwargs["endpoint"] = f"{otlp_endpoint.rstrip('/')}/v1/metrics"
        metric_readers.append(
            PeriodicExportingMetricReader(OTLPMetricExporter(**otlp_metric_kwargs))
        )
    except ImportError:
        pass

    meter_provider = MeterProvider(resource=resource, metric_readers=metric_readers)
    metrics.set_meter_provider(meter_provider)

    _tracer_provider = tracer_provider
    _meter_provider = meter_provider
    _configured = True

    if auto_instrument:
        _install_auto_instrumentation()

    _log.info(
        "otel.configure.ok",
        service_name=service_name,
        otlp_endpoint=otlp_endpoint,
        sample_ratio=sample_ratio,
        prometheus_reader=bool(_prometheus_reader),
    )


def _install_auto_instrumentation() -> None:
    """Instrument every library we can find; each import is soft."""

    for label, loader in _auto_instrumentation_loaders().items():
        try:
            loader()
        except Exception as exc:
            _log.warning("otel.instrument.failed", library=label, error=str(exc)[:200])


def _auto_instrumentation_loaders() -> dict[str, Any]:
    def _fastapi() -> None:
        # FastAPI is instrumented at app-construction time via `.instrument_app(app)`;
        # exposing the class here so callers can invoke it inside their factory.
        return

    def _httpx() -> None:
        from opentelemetry.instrumentation.httpx import (
            HTTPXClientInstrumentor,
        )

        HTTPXClientInstrumentor().instrument()

    def _asyncpg() -> None:
        from opentelemetry.instrumentation.asyncpg import (
            AsyncPGInstrumentor,
        )

        AsyncPGInstrumentor().instrument()

    def _aio_pika() -> None:
        from opentelemetry.instrumentation.aio_pika import (
            AioPikaInstrumentor,
        )

        AioPikaInstrumentor().instrument()

    def _redis() -> None:
        from opentelemetry.instrumentation.redis import (
            RedisInstrumentor,
        )

        RedisInstrumentor().instrument()

    return {
        "fastapi": _fastapi,
        "httpx": _httpx,
        "asyncpg": _asyncpg,
        "aio_pika": _aio_pika,
        "redis": _redis,
    }


def instrument_fastapi(app: Any) -> None:
    """Call from `create_app()` right after `FastAPI(...)` to instrument the app."""

    if not _configured:
        return
    try:
        from opentelemetry.instrumentation.fastapi import (
            FastAPIInstrumentor,
        )

        FastAPIInstrumentor.instrument_app(app)
    except Exception as exc:
        _log.warning("otel.instrument_fastapi.failed", error=str(exc)[:200])


def prometheus_registry() -> Any:
    """Return the Prometheus registry backing the OTel meter provider.

    Falls back to `prometheus_client.REGISTRY` if OTel wasn't configured — that lets
    the `/metrics` endpoint still expose the default process/gc collectors.
    """

    try:
        from prometheus_client import REGISTRY
    except ImportError:
        return None

    if _prometheus_reader is None:
        return REGISTRY

    # `PrometheusMetricReader` registers a `Collector` against the default
    # `prometheus_client.REGISTRY` on init, so scraping REGISTRY yields both the
    # OTel-derived metrics and the process/gc defaults. No wrapper needed.
    return REGISTRY


def shutdown_otel() -> None:
    """Flush + shut down providers. Safe to call unconditionally."""

    global _configured
    if not _configured:
        return
    try:
        if _tracer_provider is not None and hasattr(_tracer_provider, "shutdown"):
            _tracer_provider.shutdown()
        if _meter_provider is not None and hasattr(_meter_provider, "shutdown"):
            _meter_provider.shutdown()
    except Exception as exc:
        _log.warning("otel.shutdown.failed", error=str(exc)[:200])
    finally:
        _configured = False


def is_configured() -> bool:
    return _configured


def _reset_for_tests() -> None:
    """Force a clean state — tests only. Not part of the public contract."""

    global _configured, _tracer_provider, _meter_provider, _prometheus_reader
    _configured = False
    _tracer_provider = None
    _meter_provider = None
    _prometheus_reader = None


__all__ = [
    "configure_otel",
    "instrument_fastapi",
    "is_configured",
    "prometheus_registry",
    "shutdown_otel",
]
