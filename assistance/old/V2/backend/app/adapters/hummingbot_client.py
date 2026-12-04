"""hummingbot client — probe a running hummingbot instance (docker sidecar).

hummingbot (Apache-2.0) is deployed docker-first; its backend-api lives in a
separate repo.  We probe the configured ``EMPORION_HUMMINGBOT_URL`` with
httpx; empty URL → ``not_configured`` structured result.

Use it to check market-making bot status before routing MM strategies there.
"""
from __future__ import annotations

from typing import Any

import httpx

from ..config import settings


def available() -> bool:
    return bool(settings.hummingbot_url)


async def _get(path: str, **params: Any) -> dict[str, Any]:
    base = (settings.hummingbot_url or "").rstrip("/")
    if not base:
        return {"ok": False, "not_configured": True,
                "error": "hummingbot_url is empty — deploy hummingbot "
                         "(docker) and set EMPORION_HUMMINGBOT_URL"}
    url = f"{base}{path if path.startswith('/') else '/' + path}"
    try:
        async with httpx.AsyncClient(timeout=8) as ac:
            resp = await ac.get(url, params=params or None)
        if resp.status_code >= 400:
            return {"ok": False, "status": resp.status_code,
                    "error": resp.text[:300]}
        try:
            return {"ok": True, "data": resp.json()}
        except ValueError:
            return {"ok": False, "error": "non-JSON response from hummingbot"}
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"hummingbot unreachable: {exc}"}


async def status() -> dict[str, Any]:
    """Liveness + brief state of the configured hummingbot instance."""
    return await _get("/status")


async def get(path: str, **params: Any) -> dict[str, Any]:
    """Arbitrary GET against the hummingbot API."""
    return await _get(path, **params)
