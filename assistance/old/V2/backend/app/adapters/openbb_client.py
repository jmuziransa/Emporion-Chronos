"""OpenBB client — HTTP sidecar for "everything else" market data.

OpenBB Platform (Apache-2.0) runs as a sidecar; we call it with httpx.  Set
``EMPORION_OPENBB_URL`` (e.g. ``http://localhost:8000``) to activate.  Empty
URL → ``not_configured`` structured result — never an exception.

Typical paths: ``/api/v1/equity/price/historical?symbol=AAPL``, mapped by the
caller into our candle/quote schema.
"""
from __future__ import annotations

from typing import Any

import httpx

from ..config import settings


def available() -> bool:
    return bool(settings.openbb_url)


async def get(path: str, **params: Any) -> dict[str, Any]:
    """GET ``<openbb_url><path>?params`` — JSON dict or a structured result."""
    base = (settings.openbb_url or "").rstrip("/")
    if not base:
        return {"ok": False, "not_configured": True,
                "error": "openbb_url is empty — deploy the OpenBB sidecar and "
                         "set EMPORION_OPENBB_URL"}
    url = f"{base}{path if path.startswith('/') else '/' + path}"
    try:
        async with httpx.AsyncClient(timeout=15) as ac:
            resp = await ac.get(url, params=params or None)
        if resp.status_code >= 400:
            return {"ok": False, "status": resp.status_code,
                    "error": resp.text[:300]}
        try:
            return {"ok": True, "data": resp.json()}
        except ValueError:
            return {"ok": False, "error": "non-JSON response from OpenBB"}
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"OpenBB sidecar unreachable: {exc}"}
