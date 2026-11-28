"""Integrations router — third-party adapter registry + MCP catalog +
worldmonitor status.

NOTE: static routes (`/mcp-catalog`, `/worldmonitor`) are declared BEFORE the
`/{adapter_id}` path-parameter route so FastAPI resolves them first.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from ..adapters import mcp_catalog, registry
from ..deps import get_current_user, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/integrations", tags=["integrations"])


def _unavailable() -> JSONResponse:
    return JSONResponse({"ok": False, "error": "engine not available"},
                        status_code=503)


@router.get("")
async def list_integrations(user: Annotated[dict, Depends(get_current_user)]):
    adapters = registry.all_adapters()
    return {"ok": True, "adapters": adapters, "total": len(adapters)}


@router.get("/mcp-catalog")
async def mcp_catalog_list(user: Annotated[dict, Depends(get_current_user)]):
    """MCP servers (ours + alpaca/jesse/gs-quant/vibe-trading/metatrader peers)."""
    catalog = mcp_catalog.catalog()
    return {"ok": True, "catalog": catalog, "total": len(catalog)}


@router.get("/worldmonitor")
async def worldmonitor(user: Annotated[dict, Depends(get_current_user)],
                       engines: Annotated[EngineHub, Depends(get_engines)]):
    """Worldmonitor sidecar status via the data engine."""
    data = engines.data
    if data is None:
        return _unavailable()
    wm = getattr(data, "worldmonitor", None)
    status_fn = getattr(wm, "status", None)
    if callable(status_fn):
        return {"ok": True, "worldmonitor": status_fn()}
    status_fn = getattr(data, "worldmonitor_status", None)
    if callable(status_fn):
        return {"ok": True, "worldmonitor": status_fn()}
    return _unavailable()


@router.get("/{adapter_id}")
async def get_integration(adapter_id: str,
                          user: Annotated[dict, Depends(get_current_user)]):
    spec = registry.get(adapter_id)
    if spec is None:
        raise HTTPException(404, f"unknown adapter '{adapter_id}'")
    return {"ok": True, "adapter": spec}
