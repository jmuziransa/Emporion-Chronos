"""The core's client for the Node sidecar (Plan §13) — localhost REST only
(§12's tier rule). The core never links the AGPL cores; it speaks HTTP to
this separate process, which is what keeps the Python core outside the AGPL
boundary (§11 Option B, decision B1)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .core.config import get_settings

logger = logging.getLogger(__name__)


class SidecarError(RuntimeError):
    pass


class SidecarClient:
    def __init__(self, base_url: str | None = None, timeout: float = 30.0) -> None:
        self.base_url = base_url or get_settings().sidecar_url
        self.timeout = timeout

    # -- §29.5's worked example -------------------------------------------------

    def validate(self, source: str, *, version: int = 6) -> dict[str, Any]:
        """POST /pine/validate — the editor's first pass (§51.1). Returns
        {ok, errors: [{line, col, message}], warnings: [...]}."""
        payload = {"language": "pine", "version": version, "source": source}
        r = self._post("/pine/validate", payload)
        if r.status_code != 200:
            raise SidecarError(f"sidecar validate failed: {r.status_code} {r.text[:200]}")
        body = r.json()
        if not body.get("ok"):
            logger.info("pine validation errors: %s", body.get("errors"))
        return body

    def backtest(self, source: str, candles: list[dict[str, Any]],
                 inputs: dict[str, Any] | None = None) -> dict[str, Any]:
        """POST /pine/backtest — the headless run over candles (§13.4). The
        core layers the per-venue cost model on this envelope (§25.2)."""
        payload = {"source": source, "candles": candles}
        if inputs:
            payload["inputs"] = inputs
        r = self._post("/pine/backtest", payload)
        if r.status_code != 200:
            raise SidecarError(f"sidecar backtest failed: {r.status_code} {r.text[:200]}")
        body = r.json()
        if not body.get("ok"):
            raise SidecarError(f"backtest error: {body.get('error')}")
        return body

    def health(self) -> dict[str, Any]:
        r = self._get("/health")
        r.raise_for_status()
        return r.json()

    # -- transport -----------------------------------------------------------

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=self.timeout)

    def _post(self, path: str, payload: dict) -> httpx.Response:
        with self._client() as c:
            return c.post(path, json=payload)

    def _get(self, path: str) -> httpx.Response:
        with self._client() as c:
            return c.get(path)
