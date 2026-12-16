"""The Market section's quote panels (Plan §16.3, D52) — a server-side
same-origin proxy of the WorldMonitor instance's keyless market endpoints,
cached for five minutes (matching the relay's seed cadence, far under the
endpoints' 60 req/min anonymous limit), with the keyless public-source
fallback when the instance is down.

Same-origin is required: the project pins its browser CORS to its own
domain, so the frontend never calls the instance directly (§16.3). The
monitor is watching, not trading — no order path exists here."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from .core.config import get_settings

logger = logging.getLogger(__name__)

_KEYLESS_ENDPOINTS = (
    "list-market-quotes",
    "list-commodity-quotes",
    "list-crypto-quotes",
    "get-fear-greed-index",
)

# public-source fallbacks the relay itself uses (§16.3)
_FALLBACKS = {
    "list-crypto-quotes": "https://api.coingecko.com/api/v3/simple/price"
                          "?ids=bitcoin,ethereum&vs_currencies=usd",
}


class MonitorProxy:
    def __init__(self, base_url: str | None = None, cache_seconds: int | None = None) -> None:
        settings = get_settings()
        self.base_url = base_url or settings.monitor_base_url
        self.cache_seconds = settings.monitor_cache_seconds if cache_seconds is None else cache_seconds
        self._cache: dict[str, tuple[float, Any]] = {}

    def quotes(self, endpoint: str) -> dict[str, Any]:
        """Fetch one of the keyless endpoints through the 5-minute cache,
        falling back to the public sources when the instance is down."""
        if endpoint not in _KEYLESS_ENDPOINTS:
            raise ValueError(f"unknown monitor endpoint: {endpoint}")
        cached = self._cache.get(endpoint)
        now = time.monotonic()
        if cached and now - cached[0] < self.cache_seconds:
            return cached[1]
        try:
            with httpx.Client(base_url=self.base_url, timeout=5.0) as client:
                resp = client.get(f"/api/{endpoint}")
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:  # the instance is down — the honest degraded path
            logger.warning("monitor endpoint %s unavailable (%s); public-source fallback", endpoint, exc)
            data = self._fallback(endpoint)
        self._cache[endpoint] = (now, data)
        return data

    def _fallback(self, endpoint: str) -> dict[str, Any]:
        url = _FALLBACKS.get(endpoint)
        if not url:
            return {"degraded": True, "source": "public-fallback", "data": None}
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                return {"degraded": True, "source": "public-fallback",
                        "endpoint": endpoint, "data": resp.json()}
        except Exception:
            return {"degraded": True, "source": "unavailable", "data": None}


_PROXY: MonitorProxy | None = None


def get_monitor_proxy() -> MonitorProxy:
    global _PROXY
    if _PROXY is None:
        _PROXY = MonitorProxy()
    return _PROXY
