"""Overview v2 router — the dashboard landing data.

Aggregates the analytics engine's platform-wide stats with live engine
status and the app version.  Follows the analytics.py router pattern.
"""
from __future__ import annotations

import inspect

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ..deps import get_current_user, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/overview", tags=["overview"])

_UNSET = object()


async def _call(engine, names: tuple[str, ...], *args, **kwargs):
    """First-callable dispatch — sibling engines land in parallel, so try the
    contract method names in order; awaits async engine methods transparently."""
    for name in names:
        fn = getattr(engine, name, None)
        if callable(fn):
            try:
                result = fn(*args, **kwargs)
            except TypeError:
                continue          # signature mismatch — try the next contract name
            if inspect.isawaitable(result):
                result = await result
            return result
    return _UNSET


def _unavailable() -> JSONResponse:
    return JSONResponse({"ok": False, "error": "engine not available"},
                        status_code=503)


@router.get("")
async def overview(request: Request,
                   user: Annotated[dict, Depends(get_current_user)],
                   engines: Annotated[EngineHub, Depends(get_engines)]):
    """Total revenue, by-category analysis, equity curve, alerts + engines."""
    analytics = engines.analytics
    if analytics is None:
        return _unavailable()
    stats = await _call(analytics, ("overview_stats", "overview", "stats"))
    if stats is _UNSET or not isinstance(stats, dict):
        return _unavailable()
    stats = dict(stats)
    stats["engines"] = engines.status()
    stats["version"] = request.app.version
    stats["ok"] = True
    return stats


@router.get("/categories")
async def categories(user: Annotated[dict, Depends(get_current_user)],
                     engines: Annotated[EngineHub, Depends(get_engines)]):
    """By-category breakdown only (copier / strategies / lab / backtest /
    quant / ai / marketplace / risk / monitoring)."""
    analytics = engines.analytics
    if analytics is None:
        return _unavailable()
    stats = await _call(analytics, ("overview_stats", "overview", "stats"))
    if stats is _UNSET or not isinstance(stats, dict):
        return _unavailable()
    by_category = stats.get("by_category") or {}
    if not by_category:
        return _unavailable()
    return {"ok": True, "by_category": by_category}
