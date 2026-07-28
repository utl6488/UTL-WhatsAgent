"""Observability primitives: structured logging, tracing, metrics."""

from utl_shared.observability.logging import (
    bind_context,
    clear_context,
    configure_logging,
    get_logger,
)
from utl_shared.observability.otel import (
    configure_otel,
    instrument_fastapi,
    prometheus_registry,
    shutdown_otel,
)
from utl_shared.observability.otel import (
    is_configured as is_otel_configured,
)
from utl_shared.observability.propagation import (
    extract_trace_context,
    inject_trace_headers,
)
from utl_shared.observability.sentry import init_sentry

__all__ = [
    "bind_context",
    "clear_context",
    "configure_logging",
    "configure_otel",
    "extract_trace_context",
    "get_logger",
    "init_sentry",
    "inject_trace_headers",
    "instrument_fastapi",
    "is_otel_configured",
    "prometheus_registry",
    "shutdown_otel",
]
