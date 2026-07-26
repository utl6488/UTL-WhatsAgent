"""Pluggable email delivery.

Two implementations ship in Phase 4:

* `InMemoryEmailSender` — collects messages in a list. Used by tests and dev fallback
  when no SMTP URL is configured.
* `SMTPEmailSender` — hands off to any SMTP server (mailhog in dev, SES/SendGrid via
  their SMTP relays in prod). Keeps the surface tiny so we can swap for provider APIs
  later without churning callers.
"""

from __future__ import annotations

import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage as _StdlibEmailMessage
from typing import Protocol
from urllib.parse import urlparse


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to: str
    subject: str
    body_text: str
    body_html: str | None = None


class EmailSender(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class InMemoryEmailSender:
    """Captures messages in memory. Backing store for tests + dev when SMTP is off."""

    def __init__(self) -> None:
        self._sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self._sent.append(message)

    @property
    def sent(self) -> list[EmailMessage]:
        return list(self._sent)

    def clear(self) -> None:
        self._sent.clear()


@dataclass(slots=True)
class SMTPEmailSender:
    """Straight-line SMTP client.

    Deliberately synchronous — Phase 4 calls this from FastAPI request handlers where
    the volume is low (invite emails, password resets). If we ever need to fan out
    marketing-scale traffic, this should get moved behind an aio-pika queue.
    """

    host: str
    port: int
    from_addr: str
    username: str | None = None
    password: str | None = None
    use_tls: bool = False
    timeout_seconds: float = 5.0
    _sent_count: int = field(default=0, init=False, repr=False)

    def send(self, message: EmailMessage) -> None:
        msg = _StdlibEmailMessage()
        msg["From"] = self.from_addr
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.body_text)
        if message.body_html:
            msg.add_alternative(message.body_html, subtype="html")

        with smtplib.SMTP(self.host, self.port, timeout=self.timeout_seconds) as client:
            if self.use_tls:
                client.starttls()
            if self.username and self.password:
                client.login(self.username, self.password)
            client.send_message(msg)
        self._sent_count += 1


def build_email_sender(*, smtp_url: str | None, from_addr: str) -> EmailSender:
    """Pick between SMTP + in-memory based on configuration.

    Format: `smtp://user:pass@host:port` (or `smtp+tls://...` for STARTTLS).
    Missing / empty URL → in-memory sender (dev fallback).
    """

    if not smtp_url:
        return InMemoryEmailSender()

    parsed = urlparse(smtp_url)
    if parsed.scheme not in ("smtp", "smtp+tls"):
        raise ValueError(f"Unsupported SMTP URL scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise ValueError("SMTP URL must include a hostname")

    return SMTPEmailSender(
        host=parsed.hostname,
        port=parsed.port or (587 if parsed.scheme == "smtp+tls" else 25),
        from_addr=from_addr,
        username=parsed.username,
        password=parsed.password,
        use_tls=parsed.scheme == "smtp+tls",
    )


__all__ = [
    "EmailMessage",
    "EmailSender",
    "InMemoryEmailSender",
    "SMTPEmailSender",
    "build_email_sender",
]
