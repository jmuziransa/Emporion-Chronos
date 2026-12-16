"""Monitoring API — the dashboard's Monitoring section embed (§16.3) and
the Market section's quote panels through the same-origin proxy."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..monitor_proxy import MonitorProxy, get_monitor_proxy
from .deps import get_current_user

router = APIRouter(prefix="/api/monitor", tags=["monitoring"])


@router.get("/embed-url")
def embed_url(user=Depends(get_current_user), settings=None) -> dict:
    """The Monitoring tab's iframe target — the project's official /embed
    surface, as configuration (NEXT_PUBLIC_MONITOR_EMBED_URL, §16.3)."""
    from ..core.config import get_settings

    base = get_settings().monitor_base_url
    return {"embed_url": f"{base}/embed", "source": "worldmonitor (unmodified, D52)"}


@router.get("/quotes/{endpoint}")
def quotes(endpoint: str, user=Depends(get_current_user),
           proxy: MonitorProxy = Depends(get_monitor_proxy)) -> dict:
    """The Market section's quote panels: keyless endpoints through the
    server-side proxy (5-minute cache, public-source fallback)."""
    try:
        return proxy.quotes(endpoint)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
