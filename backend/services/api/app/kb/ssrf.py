"""SSRF guard for KB URL uploads.

Any URL the user submits gets:

1. Scheme allowlist (http/https).
2. DNS resolution.
3. Rejection if the resolved address falls into private / loopback / link-local /
   multicast / reserved space, or is the AWS/GCP metadata IP.

We only reject after resolution — a hostname that starts with a public domain but
CNAMEs to a private IP (e.g., attacker-controlled DNS) still gets blocked.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

_ALLOWED_SCHEMES = frozenset({"http", "https"})
_CLOUD_METADATA_IPS = frozenset(
    {
        "169.254.169.254",  # AWS / GCP / Azure IMDS
        "fd00:ec2::254",  # AWS IPv6 IMDS
    }
)


class SsrfViolationError(Exception):
    """URL points at a private / loopback / metadata address."""


def ensure_url_safe(url: str, *, timeout_seconds: float = 2.0) -> None:
    """Raise `SsrfViolationError` if the URL is unsafe to fetch server-side."""

    parsed = urlparse(url)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise SsrfViolationError(f"scheme not allowed: {parsed.scheme!r}")

    host = parsed.hostname
    if not host:
        raise SsrfViolationError("URL has no host component")

    # Reject if the raw host is already a private-range literal (attacker can skip DNS).
    try:
        addr_literal = ipaddress.ip_address(host)
    except ValueError:
        addr_literal = None
    if addr_literal is not None:
        _reject_if_unsafe(addr_literal, hostname=host)

    # Resolve all A/AAAA and reject if any of them is unsafe.
    try:
        addr_infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise SsrfViolationError(f"DNS resolution failed for {host!r}: {exc}") from exc

    resolved: set[str] = set()
    for info in addr_infos:
        sockaddr = info[4]
        raw = sockaddr[0]
        if not isinstance(raw, str):
            continue
        if raw in resolved:
            continue
        resolved.add(raw)
        ip_str = raw
        try:
            addr = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        _reject_if_unsafe(addr, hostname=host)


def _reject_if_unsafe(
    addr: ipaddress.IPv4Address | ipaddress.IPv6Address, *, hostname: str
) -> None:
    if str(addr) in _CLOUD_METADATA_IPS:
        raise SsrfViolationError(f"cloud-metadata address blocked: {addr}")
    if addr.is_private:
        raise SsrfViolationError(f"host {hostname!r} resolves to private address {addr}")
    if addr.is_loopback:
        raise SsrfViolationError(f"loopback address blocked: {addr}")
    if addr.is_link_local:
        raise SsrfViolationError(f"link-local address blocked: {addr}")
    if addr.is_multicast:
        raise SsrfViolationError(f"multicast address blocked: {addr}")
    if addr.is_reserved:
        raise SsrfViolationError(f"reserved address blocked: {addr}")
    if addr.is_unspecified:
        raise SsrfViolationError(f"unspecified address blocked: {addr}")


__all__ = ["SsrfViolationError", "ensure_url_safe"]
