"""Discord channel — incoming webhook via httpx (3s timeout).

Zeroed by default: the webhook URL comes from the channel config
(``{"url": "..."}``) or ``settings.notifications_discord_webhook``; both are
empty by default -> ``{"status": "not_configured", ...}``.
"""
from __future__ import annotations

from typing import Any

TIMEOUT_SEC = 3.0


async def send_discord(config: dict[str, Any], settings_obj: Any,
                       subject: str, body: str) -> dict[str, Any]:
    """POST {"content": ...} to a Discord incoming webhook."""
    url = str((config or {}).get("url", "") or "") or \
        str(getattr(settings_obj, "notifications_discord_webhook", "") or "")
    if not url:
        return {"status": "not_configured", "reason": "Discord webhook URL not configured"}
    try:
        import httpx

        async with httpx.AsyncClient(timeout=TIMEOUT_SEC) as client:
            resp = await client.post(url, json={"content": f"**{subject}**\n\n{body}"})
        if 200 <= resp.status_code < 300:
            return {"status": "sent", "detail": "discord webhook"}
        return {"status": "failed",
                "reason": f"discord HTTP {resp.status_code}: {resp.text[:200]}"}
    except Exception as exc:  # noqa: BLE001 — sending never raises
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
