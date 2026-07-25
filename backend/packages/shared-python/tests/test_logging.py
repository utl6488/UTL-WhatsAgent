"""Sanity tests for the structured logging module."""

from __future__ import annotations

import io
import json
import logging

import pytest

from utl_shared.observability.logging import (
    bind_context,
    clear_context,
    configure_logging,
    get_logger,
)


@pytest.fixture(autouse=True)
def _reset() -> None:
    clear_context()
    yield
    clear_context()


def _capture_stdout(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    buf = io.StringIO()
    configure_logging(service_name="test-service", level="INFO")
    root = logging.getLogger()
    for handler in root.handlers:
        if isinstance(handler, logging.StreamHandler):
            handler.setStream(buf)  # type: ignore[attr-defined]
    return buf


def test_logger_emits_json_with_canonical_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = _capture_stdout(monkeypatch)
    logger = get_logger("utl_shared.test")
    logger.info("hello", widget="thing")
    line = buf.getvalue().strip().splitlines()[-1]
    payload = json.loads(line)
    assert payload["event"] == "hello"
    assert payload["service"] == "test-service"
    assert payload["level"] == "info"
    assert payload["widget"] == "thing"
    assert payload["correlation_id"] is None
    assert payload["tenant_id"] is None
    assert "timestamp" in payload


def test_context_binding_flows_through(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = _capture_stdout(monkeypatch)
    bind_context(correlation_id="cid-123", tenant_id="tnt-9", user_id="usr-1")
    get_logger().info("scoped")
    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["correlation_id"] == "cid-123"
    assert payload["tenant_id"] == "tnt-9"
    assert payload["user_id"] == "usr-1"


def test_clear_context_drops_bindings(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = _capture_stdout(monkeypatch)
    bind_context(correlation_id="cid-x")
    clear_context()
    get_logger().info("bare")
    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["correlation_id"] is None
