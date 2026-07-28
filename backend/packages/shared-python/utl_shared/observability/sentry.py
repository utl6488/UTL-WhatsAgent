"""Sentry initialization helper.

`init_sentry()` is a no-op when `SENTRY_DSN` is unset — that's the norm for local dev
and unit tests. In staging/prod compose files SENTRY_DSN is populated and this
function wires the FastAPI + logging integrations so exceptions and error-level log
records flow through automatically.

Kept behind a soft import so a service that skips the `[observability]` extra can
still call this function without ImportError.
"""

from __future__ import annotations

from utl_shared.observability.logging import get_logger

_log = get_logger(__name__)

_initialized: bool = False


def init_sentry(
    *,
    service_name: str,
    dsn: str | None,
    environment: str = "local",
    release: str | None = None,
    sample_rate: float = 1.0,
    traces_sample_rate: float = 0.1,
) -> None:
    """Idempotently initialize Sentry. No-op if `dsn` is falsy."""

    global _initialized
    if not dsn:
        _log.debug("sentry.init.skipped_no_dsn")
        return
    if _initialized:
        _log.debug("sentry.init.skipped_already_initialized")
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.logging import (
            LoggingIntegration,
        )
    except ImportError as exc:
        _log.warning("sentry.init.sdk_unavailable", error=str(exc))
        return

    integrations = [
        # Capture logging.WARNING+ as breadcrumbs, ERROR+ as events. Structlog is
        # already routed through stdlib logging in `configure_logging`, so this
        # picks up structlog output too.
        LoggingIntegration(level=None, event_level="ERROR"),
    ]
    # FastAPI integration is optional — only load if fastapi is present in the venv.
    try:
        from sentry_sdk.integrations.fastapi import (
            FastApiIntegration,
        )

        integrations.append(FastApiIntegration())
    except ImportError:
        pass

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release,
        sample_rate=sample_rate,
        traces_sample_rate=traces_sample_rate,
        integrations=integrations,
        # Structlog puts the message on `event`; server_name + service tag give the
        # dashboard filter columns operators expect.
        server_name=service_name,
    )
    sentry_sdk.set_tag("service", service_name)
    _initialized = True
    _log.info("sentry.init.ok", service_name=service_name, environment=environment)


def is_initialized() -> bool:
    return _initialized


def _reset_for_tests() -> None:
    """Force a clean state — tests only."""

    global _initialized
    _initialized = False


__all__ = ["init_sentry", "is_initialized"]
