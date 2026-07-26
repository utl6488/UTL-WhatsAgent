"""SSRF guard: private/loopback/metadata rejected, public accepted."""

from __future__ import annotations

import pytest

from app.kb.ssrf import SsrfViolationError, ensure_url_safe


def test_rejects_bad_scheme() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("file:///etc/passwd")


def test_rejects_loopback_literal() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("http://127.0.0.1/some/path")


def test_rejects_private_range_literal() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("https://10.0.0.5/kb")


def test_rejects_metadata_ip() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("http://169.254.169.254/latest/meta-data/")


def test_rejects_link_local() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("http://169.254.100.100/")


def test_rejects_localhost_by_name() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("http://localhost:8080/")


def test_rejects_bad_url() -> None:
    with pytest.raises(SsrfViolationError):
        ensure_url_safe("http:///no-host")
