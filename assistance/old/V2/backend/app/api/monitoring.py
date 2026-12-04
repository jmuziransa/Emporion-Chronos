"""Monitoring router — platform health, alerts, engine status.

Backs the dashboard Monitoring section; any service can consume the same
data via these endpoints (the monitoring engine is the single source).
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database, now
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


@router.get("/overview")
async def overview(user: Annotated[dict, Depends(get_current_user)],
                   db: Annotated[Database, Depends(get_db)],
                   engines: Annotated[EngineHub, Depends(get_engines)]):
    return engines.monitoring.overview()


@router.get("/alerts")
async def alerts(user: Annotated[dict, Depends(get_current_user)],
                 db: Annotated[Database, Depends(get_db)],
                 severity: str | None = None, limit: int = 100, offset: int = 0):
    sql = "SELECT * FROM monitor_alerts WHERE (user_id=? OR user_id IS NULL)"
    params: list = [user["id"]]
    if severity:
        sql += " AND severity=?"
        params.append(severity)
    sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    total = db.one("SELECT COUNT(*) AS n FROM monitor_alerts WHERE (user_id=? OR user_id IS NULL)",
                   (user["id"],))
    return {"alerts": [dict(r) for r in rows], "total": total["n"] if total else 0}


@router.post("/alerts/{alert_id}/resolve")
async def resolve_alert(alert_id: int,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)]):
    row = db.one("SELECT * FROM monitor_alerts WHERE id=? AND (user_id=? OR user_id IS NULL)",
                 (alert_id, user["id"]))
    if not row:
        raise HTTPException(404, "alert not found")
    db.execute("UPDATE monitor_alerts SET resolved_at=? WHERE id=?", (now(), alert_id))
    return {"id": alert_id, "resolved": True}


@router.get("/engines")
async def engines_status(engines: Annotated[EngineHub, Depends(get_engines)]):
    return {"engines": engines.status()}
