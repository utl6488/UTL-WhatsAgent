"""W3C trace-context propagation over AMQP headers.

Publishers call `inject_trace_headers(headers_dict)` right before `Message(...)`;
the propagator adds `traceparent` (+ `tracestate` when set) into the same dict.
Consumers call `extract_trace_context(headers_dict)` and pass the returned
`Context` into `tracer.start_as_current_span(..., context=parent)` so the child
span attaches to the trace the publisher started.

Same shape as the OTel W3C standard, so a Node service that emits `traceparent`
into AMQP headers stitches transparently into a Python consumer's spans.

Soft-imports OpenTelemetry — falls back to identity operations if the SDK isn't
installed (keeps observability optional across the codebase).
"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from typing import Any


def inject_trace_headers(headers: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    """Merge W3C trace-context keys from the current span into `headers`. In-place + returned."""

    try:
        from opentelemetry.propagate import inject
    except ImportError:
        return headers

    # The default global propagator is a composite of TraceContext + Baggage — that's
    # exactly what we want for cross-service correlation without extra wiring.
    inject(headers)  # type: ignore[arg-type]
    return headers


def extract_trace_context(headers: Mapping[str, Any] | None) -> Any:
    """Return an OTel `Context` reconstructed from AMQP headers. `None` if no SDK."""

    if headers is None:
        return None
    try:
        from opentelemetry.propagate import extract
    except ImportError:
        return None
    return extract(dict(headers))


__all__ = ["extract_trace_context", "inject_trace_headers"]
