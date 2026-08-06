"""Outbound email: sender abstraction + built-in templates."""

from app.email.sender import (
    EmailMessage,
    EmailSender,
    InMemoryEmailSender,
    SMTPEmailSender,
    build_email_sender,
)
from app.email.templates import render_invite_email, render_password_reset_email

__all__ = [
    "EmailMessage",
    "EmailSender",
    "InMemoryEmailSender",
    "SMTPEmailSender",
    "build_email_sender",
    "render_invite_email",
    "render_password_reset_email",
]
