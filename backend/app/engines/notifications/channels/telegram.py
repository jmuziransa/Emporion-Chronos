"""Telegram channel — Bot API sendMessage via httpx (3s timeout).

Zeroed by default: ``settings.notifications_telegram_token`` empty ->
``{"status": "not_configured", ...}``; the chat id comes from the channel
config (``{"chat_id": "..."}``) or the global settings placeholder.
"""
from __future__ import annotations

from typing import Any

API_BASE = "https://api.telegram.org"
TIMEOUT_SEC = 3.0


async def send_telegram(config: dict[str, Any], settings_obj: Any,
                        subject: str, body: str) -> dict[str, Any]:
    """POST a message to api.telegram.org/bot<token>/sendMessage."""
    token = getattr(settings_obj, "notifications_telegram_token", "") or ""
    if not token:
        return {"status": "not_configured", "reason": "Telegram token not configured"}

    chat_id = str((config or {}).get("chat_id", "") or "") or \
        str(getattr(settings_obj, "notifications_telegram_chat_id", "") or "")
    if not chat_id:
        return {"status": "not_configured", "reason": "Telegram chat_id missing"}

    url = f"{API_BASE}/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": f"{subject}\n\n{body}"}
    try:
        import httpx

        async with httpx.AsyncClient(timeout=TIMEOUT_SEC) as client:
            resp = await client.post(url, json=payload)
        if resp.status_code == 200:
            return {"status": "sent", "detail": f"telegram chat {chat_id}"}
        return {"status": "failed",
                "reason": f"telegram HTTP {resp.status_code}: {resp.text[:200]}"}
    except Exception as exc:  # noqa: BLE001 — sending never raises
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}


def telegram_url(token: str) -> str:
    """Helper for tests: the sendMessage URL for a bot token."""
    return f"{API_BASE}/bot{token}/sendMessage"
