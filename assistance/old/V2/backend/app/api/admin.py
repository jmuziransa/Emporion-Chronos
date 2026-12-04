"""Admin router — users, kill switch, platform stats, all copiers."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ..database import Database, now
from ..deps import get_bus, get_current_user, get_db, get_engine, require_role
from ..events import EventBus

router = APIRouter(prefix="/admin", tags=["admin"],
                   dependencies=[Depends(require_role("admin"))])


@router.get("/users")
async def users(db: Annotated[Database, Depends(get_db)]):
    rows = db.query("SELECT id,email,role,is_active,created_at FROM users ORDER BY created_at")
    return {"users": [{k: r[k] for k in r.keys()} for r in rows]}


@router.get("/stats")
async def stats(db: Annotated[Database, Depends(get_db)],
                user: Annotated[dict, Depends(get_current_user)],
                engine=Depends(get_engine)):
    def count(sql: str, params: tuple = ()) -> int:
        return db.one(sql, params)[0]

    return {
        "users": count("SELECT COUNT(*) FROM users"),
        "accounts": count("SELECT COUNT(*) FROM broker_accounts"),
        "accounts_by_platform": {
            r["platform"]: r["n"] for r in db.query(
                "SELECT platform, COUNT(*) AS n FROM broker_accounts GROUP BY platform")
        },
        "copiers": count("SELECT COUNT(*) FROM copiers"),
        "active_copiers": count("SELECT COUNT(*) FROM copiers WHERE status='active'"),
        "orders": count("SELECT COUNT(*) FROM orders"),
        "positions_open": count("SELECT COUNT(*) FROM positions WHERE status='open'"),
        "copy_links": count("SELECT COUNT(*) FROM copy_links"),
        "engine": engine.status(),
    }


@router.get("/copiers")
async def all_copiers(db: Annotated[Database, Depends(get_db)]):
    rows = db.query(
        "SELECT c.*, u.email AS owner, ba.label AS master_label "
        "FROM copiers c JOIN users u ON u.id=c.user_id "
        "LEFT JOIN broker_accounts ba ON ba.id=c.master_account_id ORDER BY c.created_at DESC"
    )
    return {"copiers": [{k: r[k] for k in r.keys()} for r in rows]}


@router.post("/kill-switch")
async def kill_switch(body: dict,
                      db: Annotated[Database, Depends(get_db)],
                      bus: Annotated[EventBus, Depends(get_bus)]):
    enabled = bool(body.get("enabled"))
    db.set_state("kill_switch", "1" if enabled else "0")
    bus.emit(None, "engine.kill_switch", {"enabled": enabled, "at": now()})
    return {"kill_switch": enabled}
