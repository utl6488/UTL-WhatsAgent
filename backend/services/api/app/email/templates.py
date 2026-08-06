"""Renderers for outbound emails.

Deliberately hand-written strings for Phase 4: three transactional templates aren't
worth pulling in Jinja2 for. When we grow to marketing / branded emails the sender
can start consuming pre-rendered HTML from an object-store bucket.
"""

from __future__ import annotations

from app.email.sender import EmailMessage


def render_invite_email(
    *,
    to: str,
    company_name: str,
    inviter_name: str | None,
    role_name: str,
    accept_url: str,
    expires_in_hours: int,
) -> EmailMessage:
    inviter = f"{inviter_name} at " if inviter_name else ""

    subject = f"You're invited to {company_name} on UTL-WhatsAgent"
    text = (
        f"Hi,\n\n"
        f"{inviter}{company_name} has invited you to join their team on UTL-WhatsAgent "
        f"as a {role_name}.\n\n"
        f"Click here to accept the invitation:\n"
        f"{accept_url}\n\n"
        f"This link expires in {expires_in_hours} hours.\n\n"
        f"If you weren't expecting this, you can safely ignore this email.\n"
    )
    html = (
        f"<p>Hi,</p>"
        f"<p>{inviter}<strong>{company_name}</strong> has invited you to join their "
        f"team on UTL-WhatsAgent as a <strong>{role_name}</strong>.</p>"
        f'<p><a href="{accept_url}">Accept the invitation</a></p>'
        f"<p>This link expires in {expires_in_hours} hours.</p>"
        f"<p>If you weren't expecting this, you can safely ignore this email.</p>"
    )
    return EmailMessage(to=to, subject=subject, body_text=text, body_html=html)


def render_password_reset_email(
    *,
    to: str,
    reset_url: str,
    expires_in_hours: int,
) -> EmailMessage:
    subject = "Reset your UTL-WhatsAgent password"
    text = (
        f"Hi,\n\n"
        f"We received a request to reset your password. Click the link below to set "
        f"a new one:\n\n"
        f"{reset_url}\n\n"
        f"This link expires in {expires_in_hours} hour(s).\n\n"
        f"If you didn't request a password reset, you can safely ignore this email — "
        f"your current password will keep working.\n"
    )
    html = (
        f"<p>Hi,</p>"
        f"<p>We received a request to reset your password.</p>"
        f'<p><a href="{reset_url}">Reset your password</a></p>'
        f"<p>This link expires in {expires_in_hours} hour(s).</p>"
        f"<p>If you didn't request a password reset, you can safely ignore this "
        f"email — your current password will keep working.</p>"
    )
    return EmailMessage(to=to, subject=subject, body_text=text, body_html=html)


__all__ = ["render_invite_email", "render_password_reset_email"]
