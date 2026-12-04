"""Notification channels package.

Each channel module exposes ``send_<kind>(config, settings_obj, subject,
body) -> dict`` returning one of:
    {"status": "sent", ...}
    {"status": "not_configured", "reason": ...}
    {"status": "failed", "reason": ...}

Every sender is inert while the corresponding settings placeholders are
empty (beta: nothing is configured by default) and NEVER raises.
"""
from __future__ import annotations

from .discord import send_discord
from .email import send_email
from .telegram import send_telegram
from .webhook import send_webhook

CHANNEL_KINDS = ("email", "telegram", "discord", "webhook")

CHANNEL_SENDERS = {
    "email": send_email,
    "telegram": send_telegram,
    "discord": send_discord,
    "webhook": send_webhook,
}

__all__ = [
    "CHANNEL_KINDS",
    "CHANNEL_SENDERS",
    "send_discord",
    "send_email",
    "send_telegram",
    "send_webhook",
]
