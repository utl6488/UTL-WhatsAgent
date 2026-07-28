"""Phase 13 — OTel bootstrap, log-record trace injection, AMQP propagation.

The bootstrap test forces a fresh state via `_reset_for_tests`, installs the
providers with an in-memory span processor, emits one span, and asserts the
structlog record picked up the matching trace_id + span_id — that's the "logs
correlate with traces" contract.

The AMQP propagation test round-trips through a plain dict (no broker needed):
inject on the publisher side, extract on the consumer side, start a child span,
and assert the child's trace_id matches the parent's.
"""

from __future__ import annotations

import io
import json
import logging

import pytest
from opentelemetry import trace as otel_trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from utl_shared.observability.logging import (
    clear_context,
    configure_logging,
    get_logger,
)
from utl_shared.observability.otel import _reset_for_tests as reset_otel
from utl_shared.observability.propagation import (
    extract_trace_context,
    inject_trace_headers,
)
from utl_shared.observability.sentry import (
    _reset_for_tests as reset_sentry,
)
from utl_shared.observability.sentry import (
    init_sentry,
    is_initialized,
)


@pytest.fixture(autouse=True)
def _reset() -> None:
    clear_context()
    reset_otel()
    reset_sentry()
    yield
    clear_context()
    reset_otel()
    reset_sentry()


@pytest.fixture
def span_capture() -> tuple[InMemorySpanExporter, otel_trace.Tracer]:
    """Install a TracerProvider with an in-memory exporter and return both."""

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    # `set_tracer_provider` warns if we replace an existing one — that's fine in tests.
    otel_trace.set_tracer_provider(provider)
    tracer = otel_trace.get_tracer("phase13.test")
    return exporter, tracer


def _capture_logs() -> io.StringIO:
    buf = io.StringIO()
    configure_logging(service_name="phase13-test", level="INFO")
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler):
            handler.setStream(buf)  # type: ignore[attr-defined]
    return buf


def test_log_record_carries_trace_id_and_span_id_inside_span(
    span_capture: tuple[InMemorySpanExporter, otel_trace.Tracer],
) -> None:
    _, tracer = span_capture
    buf = _capture_logs()
    logger = get_logger("phase13")

    with tracer.start_as_current_span("unit-under-test") as span:
        span_ctx = span.get_span_context()
        logger.info("in-span")

    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["trace_id"] == f"{span_ctx.trace_id:032x}"
    assert payload["span_id"] == f"{span_ctx.span_id:016x}"


def test_log_record_trace_fields_null_when_no_active_span(
    span_capture: tuple[InMemorySpanExporter, otel_trace.Tracer],
) -> None:
    _, _tracer = span_capture
    buf = _capture_logs()
    get_logger("phase13").info("out-of-span")
    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["trace_id"] is None
    assert payload["span_id"] is None


def test_bound_trace_id_wins_over_active_span(
    span_capture: tuple[InMemorySpanExporter, otel_trace.Tracer],
) -> None:
    """A caller-forced trace_id (via bind_context) must override the OTel-derived one."""

    from utl_shared.observability.logging import bind_context

    _, tracer = span_capture
    buf = _capture_logs()

    with tracer.start_as_current_span("mismatched"):
        bind_context(trace_id="forced-trace-id")
        get_logger("phase13").info("forced")

    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["trace_id"] == "forced-trace-id"


def test_inject_and_extract_headers_stitch_parent_child_traces(
    span_capture: tuple[InMemorySpanExporter, otel_trace.Tracer],
) -> None:
    """Round-trip a traceparent through a plain dict; child span inherits parent trace_id."""

    exporter, tracer = span_capture

    headers: dict[str, str] = {"company_id": "acme", "schema_version": "1.0.0"}
    with tracer.start_as_current_span("publisher") as parent_span:
        parent_ctx = parent_span.get_span_context()
        inject_trace_headers(headers)

    # Headers survive the "trip" — assert the propagator wrote a traceparent.
    assert "traceparent" in headers
    assert parent_ctx.trace_id != 0

    parent_context = extract_trace_context(headers)
    with tracer.start_as_current_span("consumer", context=parent_context) as child_span:
        child_ctx = child_span.get_span_context()

    exporter.shutdown()

    assert child_ctx.trace_id == parent_ctx.trace_id
    assert child_ctx.span_id != parent_ctx.span_id  # different span, same trace


def test_propagation_is_soft_when_headers_missing() -> None:
    """extract_trace_context(None) must not crash — publishers may omit headers."""

    assert extract_trace_context(None) is None
    # Empty dict extracts a valid but empty Context that's harmless to pass.
    ctx = extract_trace_context({})
    assert ctx is not None


def test_init_sentry_no_op_without_dsn() -> None:
    init_sentry(service_name="phase13-test", dsn=None)
    assert not is_initialized()


def test_init_sentry_is_idempotent() -> None:
    """Two init calls with the same DSN should leave the SDK in the same state as one.

    Uses `sample_rate=0` so the SDK never actually POSTs to the (unreachable) DSN
    host — we only care that `is_initialized()` flips true and stays that way.
    """

    init_sentry(
        service_name="phase13-test",
        dsn="https://key@fakesentry.local/1",
        sample_rate=0,
        traces_sample_rate=0,
    )
    first = is_initialized()
    init_sentry(
        service_name="phase13-test",
        dsn="https://key@fakesentry.local/1",
        sample_rate=0,
        traces_sample_rate=0,
    )
    second = is_initialized()
    assert first is True
    assert second is True
