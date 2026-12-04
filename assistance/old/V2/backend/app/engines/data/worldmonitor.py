"""Worldmonitor integration — optional external status sidecar.

Pulls JSON from ``settings.monitor_api_url`` (the worldmonitor stack) with a
short timeout.  When the URL is not configured — the default — every call
returns ``{"available": False, "reason": "worldmonitor not configured"}``.
Nothing in here ever raises: the UI and engines treat it as an optional tile.
"""
from __future__ import annotations

import contextlib

import httpx

UNCONFIGURED = {"available": False, "reason": "worldmonitor not configured"}


def _base(monitor_api_url: str | None) -> str:
    return str(monitor_api_url or "").strip().rstrip("/")


def pull(monitor_api_url: str | None, path: str = "/api/status",
         timeout: float = 2.0) -> dict:
    """GET ``monitor_api_url + path`` and return a JSON-safe envelope.

    Unconfigured or unreachable -> ``{"available": False, "reason": ...}``.
    """
    base = _base(monitor_api_url)
    if not base:
        return dict(UNCONFIGURED)
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(base + str(path))
        try:
            payload = resp.json()
        except ValueError:
            payload = resp.text[:2000]
        return {
            "available": True,
            "status_code": resp.status_code,
            "url": base + str(path),
            "data": payload,
        }
    except Exception as exc:  # noqa: BLE001 — optional sidecar, never raise
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}


def status(monitor_api_url: str | None, timeout: float = 2.0) -> dict:
    """Health variant of :func:`pull` — hits the status endpoint."""
    return pull(monitor_api_url, "/api/status", timeout)
