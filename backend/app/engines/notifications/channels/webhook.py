"""Generic webhook channel — POST the notification to any URL.

The URL lives in the channel config (``{"url": "https://..."}``); empty ->
``{"status": "not_configured", ...}``.  Payload shape:

    {"subject": ..., "body": ..., "ts": "<UTC ISO>"}
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

TIMEOUT_SEC = 3.0


async def send_webhook(config: dict[str, Any], settings_obj: Any,
                       subject: str, body: str) -> dict[str, Any]:
    """POST subject/body JSON to the configured webhook URL (3s timeout)."""
    url = str((config or {}).get("url", "") or "")
    if not url:
        return {"status": "not_configured", "reason": "webhook URL not configured"}
    payload = {
        "subject": subject,
        "body": body,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        import httpx

        async with httpx.AsyncClient(timeout=TIMEOUT_SEC) as client:
            resp = await client.post(url, json=payload)
        if 200 <= resp.status_code < 300:
            return {"status": "sent", "detail": f"webhook {url}"}
        return {"status": "failed",
                "reason": f"webhook HTTP {resp.status_code}: {resp.text[:200]}"}
    except Exception as exc:  # noqa: BLE001 — sending never raises
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
