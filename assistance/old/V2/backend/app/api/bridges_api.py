"""Bridges API router — Chronos Bridge status for the dashboard.

Reads the bridge_* mirror tables directly (the EA-facing endpoints live on
the main app under /bridges/{mt5|mt4}/v1/* — see app/bridges/server.py).
Display names follow the naming rule: "MetaTrader 5" / "MetaTrader 4".
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ..database import Database
from ..deps import get_current_user, get_db, require_role

router = APIRouter(prefix="/api/v1/bridges", tags=["bridges"])

PLATFORMS: tuple[tuple[str, str], ...] = (
    ("mt5", "MetaTrader 5"),
    ("mt4", "MetaTrader 4"),
)
RECENT_EVENT_LIMIT = 5


def _terminal_out(row) -> dict:
    d = dict(row)
    d["symbols"] = Database.pj(d.get("symbols"), [])
    d["meta"] = Database.pj(d.get("meta"), {})
    return d


@router.get("/status")
async def bridges_status(user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    """Per-platform bridge health: terminals seen recently, pending
    commands, last events."""
    per_platform: dict[str, dict] = {}
    for platform_id, display in PLATFORMS:
        terminals = db.query(
            "SELECT * FROM bridge_terminals WHERE platform=? ORDER BY last_seen DESC",
            (platform_id,))
        terminal_dicts = [_terminal_out(t) for t in terminals]
        pending = db.one(
            "SELECT COUNT(*) AS n FROM bridge_commands WHERE platform=? AND status='pending'",
            (platform_id,))
        events = db.query(
            "SELECT * FROM bridge_events WHERE platform=? ORDER BY created_at DESC LIMIT ?",
            (platform_id, RECENT_EVENT_LIMIT))
        per_platform[platform_id] = {
            "id": platform_id,
            "display_name": display,
            "terminals_seen_recently": len(terminal_dicts),
            "terminals": terminal_dicts,
            "pending_commands": pending["n"] if pending else 0,
            "last_events": [dict(e) for e in events],
        }
    total_pending = sum(p["pending_commands"] for p in per_platform.values())
    return {
        "ok": True,
        "platforms": per_platform,
        "total_pending_commands": total_pending,
    }


@router.get("/terminals")
async def bridges_terminals(admin: Annotated[dict, Depends(require_role("admin"))],
                            db: Annotated[Database, Depends(get_db)]):
    """All registered bridge terminals (admin only)."""
    rows = db.query("SELECT * FROM bridge_terminals ORDER BY platform, last_seen DESC")
    out = []
    for r in rows:
        d = _terminal_out(r)
        d["display_name"] = dict(PLATFORMS).get(r["platform"], r["platform"])
        out.append(d)
    return {"ok": True, "terminals": out, "total": len(out)}
