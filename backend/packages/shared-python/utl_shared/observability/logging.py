"""Structured JSON logging configuration.

Emits one line of JSON per log event to stdout. Contract for the payload is documented in
`backend/PLAN.md` §10 — canonical fields: timestamp, level, logger, event, correlation_id,
tenant_id, user_id, service, trace_id, span_id.

Call `configure_logging()` once at process startup. Use `get_logger(__name__)` anywhere.
Per-request/per-message context (correlation_id, tenant_id, ...) is stitched in via
structlog's contextvars binding — see `bind_context` / `clear_context`.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.contextvars import (
    bind_contextvars,
    clear_contextvars,
    merge_contextvars,
)
from structlog.stdlib import BoundLogger
from structlog.types import EventDict, Processor

from utl_shared.config.settings import LogLevel

_CANONICAL_CONTEXT_KEYS: tuple[str, ...] = (
    "correlation_id",
    "tenant_id",
    "user_id",
    "trace_id",
    "span_id",
)


def _add_service(service_name: str) -> Processor:
    def processor(_logger: Any, _method: str, event_dict: EventDict) -> EventDict:
        event_dict.setdefault("service", service_name)
        return event_dict

    return processor


def _rename_event_key(_logger: Any, _method: str, event_dict: EventDict) -> EventDict:
    """structlog emits the log message under `event`; keep it there per contract."""

    # `event` is already the message field; nothing to do, but this hook exists so future
    # renames stay in one place.
    return event_dict


def _ensure_canonical_keys(_logger: Any, _method: str, event_dict: EventDict) -> EventDict:
    for key in _CANONICAL_CONTEXT_KEYS:
        event_dict.setdefault(key, None)
    return event_dict


def _inject_otel_trace_context(
    _logger: Any, _method: str, event_dict: EventDict
) -> EventDict:
    """Populate `trace_id` + `span_id` from the currently-active OTel span, if any.

    Soft-imports opentelemetry so this processor is a no-op when the SDK isn't
    installed — that preserves the "observability optional" contract.

    Explicitly bound context values (via `bind_context(trace_id=...)`) win over the
    OTel-derived values because callers may want to force a synthetic id in tests.
    """

    if event_dict.get("trace_id") is not None and event_dict.get("span_id") is not None:
        return event_dict
    try:
        from opentelemetry import trace as _otel_trace
    except ImportError:
        return event_dict

    span = _otel_trace.get_current_span()
    ctx = span.get_span_context() if span is not None else None
    if ctx is None or not ctx.is_valid:
        return event_dict

    if event_dict.get("trace_id") is None:
        event_dict["trace_id"] = f"{ctx.trace_id:032x}"
    if event_dict.get("span_id") is None:
        event_dict["span_id"] = f"{ctx.span_id:016x}"
    return event_dict


def configure_logging(
    *,
    service_name: str,
    level: LogLevel | str = LogLevel.INFO,
) -> None:
    """Idempotently configure structlog + stdlib logging for JSON output.

    Safe to call multiple times; last call wins. Stdlib loggers (uvicorn, sqlalchemy, ...)
    are routed through structlog so all output is uniformly structured.
    """

    resolved_level = level.value if isinstance(level, LogLevel) else str(level).upper()
    numeric_level = logging.getLevelName(resolved_level)
    if not isinstance(numeric_level, int):
        numeric_level = logging.INFO

    shared_processors: list[Processor] = [
        merge_contextvars,
        _add_service(service_name),
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        # Order matters: OTel injection runs BEFORE `_ensure_canonical_keys` so the
        # trace id survives, but AFTER `merge_contextvars` so a caller-bound trace_id
        # takes precedence.
        _inject_otel_trace_context,
        _ensure_canonical_keys,
        _rename_event_key,
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.JSONRenderer(),
            ],
        )
    )

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(numeric_level)

    # Quiet noisy libraries; each service can tighten further at startup.
    for noisy in ("uvicorn.access", "aio_pika", "aiormq"):
        logging.getLogger(noisy).setLevel(max(numeric_level, logging.WARNING))


def get_logger(name: str | None = None) -> BoundLogger:
    logger: BoundLogger = structlog.get_logger(name)
    return logger


def bind_context(**values: Any) -> None:
    """Bind fields (correlation_id, tenant_id, ...) into the ambient context."""

    bind_contextvars(**{k: v for k, v in values.items() if v is not None})


def clear_context() -> None:
    """Clear all context vars — call between requests/messages."""

    clear_contextvars()
