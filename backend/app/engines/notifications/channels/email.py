"""Email channel — SMTP via aiosmtplib (optional dependency).

Zeroed by default: when ``settings.notifications_smtp_host`` is empty the
sender returns ``{"status": "not_configured", ...}`` and never raises.
aiosmtplib is imported lazily (architecture rule 5) so the platform works
without it installed.
"""
from __future__ import annotations

import contextlib
from typing import Any

TIMEOUT_SEC = 3.0


async def send_email(config: dict[str, Any], settings_obj: Any,
                     subject: str, body: str) -> dict[str, Any]:
    """Send an email through the configured SMTP server.

    config: ``{"to": "user@example.com"}`` (recipient; empty -> not configured)
    credentials come from settings placeholders (all empty by default).
    """
    host = getattr(settings_obj, "notifications_smtp_host", "") or ""
    if not host:
        return {"status": "not_configured", "reason": "SMTP not configured"}

    to = str((config or {}).get("to", "") or "")
    if not to:
        return {"status": "not_configured", "reason": "email channel config has no 'to'"}

    try:
        with contextlib.suppress(ImportError):
            from email.message import EmailMessage

            import aiosmtplib  # optional dependency (rule 5)

            port = int(getattr(settings_obj, "notifications_smtp_port", 587) or 587)
            user = getattr(settings_obj, "notifications_smtp_user", "") or ""
            password = getattr(settings_obj, "notifications_smtp_pass", "") or ""
            sender = getattr(settings_obj, "notifications_email_from", "") or user or \
                "emporion@localhost"

            msg = EmailMessage()
            msg["From"] = sender
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(body)

            await aiosmtplib.send(
                msg, hostname=host, port=port,
                username=user or None, password=password or None,
                start_tls=True, timeout=TIMEOUT_SEC,
            )
            return {"status": "sent", "detail": f"email to {to} via {host}"}
        return {"status": "not_configured",
                "reason": "aiosmtplib not installed (optional dependency)"}
    except Exception as exc:  # noqa: BLE001 — sending never raises
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
