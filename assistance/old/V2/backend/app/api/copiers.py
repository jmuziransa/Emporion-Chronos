"""Copiers router — full TradersConnect-parity copier management."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_bus, get_brokers, get_current_user, get_db, get_engine
from ..events import EventBus
from ..schemas import (CopierFromTemplateIn, CopierIn, CopierPatch, CopierPauseIn,
                      TemplateFromCopierIn, TemplateIn)
from ..services import copiers as copiers_svc
from ..services.copiers import CopierError

router = APIRouter(prefix="/copiers", tags=["copiers"])


def _ensure_plan(user: dict, db: Database, kind: str) -> None:
    """Raise 402 when the user's plan cap for `kind` is reached.

    Reads the active subscription's plan limits directly (no hub needed);
    users without a subscription default to the free-tier caps.
    """
    from fastapi import HTTPException

    from ..engines.billing.service import PLAN_SPECS

    limits = PLAN_SPECS[0]["limits"]
    try:
        row = db.one(
            "SELECT p.limits AS limits FROM billing_subscriptions s "
            "JOIN billing_plans p ON p.id = s.plan_id "
            "WHERE s.user_id=? AND s.status='active' "
            "ORDER BY s.started_at DESC LIMIT 1", (user["id"],))
        if row:
            limits = db.pj(row["limits"], {}) or limits
    except Exception:  # noqa: BLE001 — no billing tables = no limits
        return
    cap = limits.get(f"max_{kind}")
    if cap is None:
        return
    table = {"accounts": "broker_accounts", "copiers": "copiers",
             "strategies": "strategies"}.get(kind)
    if table is None:
        return
    n = db.one(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=?",
               (user["id"],))["n"]
    if int(n) >= int(cap):
        raise HTTPException(402, f"plan limit reached: {kind} {n}/{cap}")


@router.get("")
async def list_copiers(user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    return {"copiers": copiers_svc.list_copiers(db, user["id"])}


@router.post("", status_code=201)
async def create_copier(body: CopierIn,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        bus: Annotated[EventBus, Depends(get_bus)]):
    _ensure_plan(user, db, "copiers")
    data = body.model_dump()
    data["followers"] = [f.model_dump() for f in body.followers]
    try:
        row = copiers_svc.create_copier(db, bus, user["id"], data)
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"copier": copiers_svc.serialize_copier(db, row)}


@router.get("/templates")
async def list_templates(user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    return {"templates": copiers_svc.list_templates(db, user["id"])}


@router.post("/templates", status_code=201)
async def create_template(body: TemplateIn,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    try:
        return {"template": copiers_svc.create_template(db, user["id"], body.name,
                                                          body.config)}
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/templates/from-copier/{copier_id}", status_code=201)
async def create_template_from_copier(copier_id: str, body: TemplateFromCopierIn,
                                       user: Annotated[dict, Depends(get_current_user)],
                                       db: Annotated[Database, Depends(get_db)]):
    try:
        return {"template": copiers_svc.create_template_from_copier(
            db, user["id"], copier_id, body.name)}
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/templates/{template_id}/create-copier", status_code=201)
async def create_copier_from_template(template_id: str, body: CopierFromTemplateIn,
                                      user: Annotated[dict, Depends(get_current_user)],
                                      db: Annotated[Database, Depends(get_db)],
                                      bus: Annotated[EventBus, Depends(get_bus)]):
    _ensure_plan(user, db, "copiers")
    data = body.model_dump()
    data["followers"] = [f.model_dump() for f in body.followers]
    try:
        row = copiers_svc.copier_from_template(db, bus, user["id"], template_id, data)
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"copier": copiers_svc.serialize_copier(db, row)}


@router.delete("/templates/{template_id}")
async def delete_template(template_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    if not copiers_svc.delete_template(db, user["id"], template_id):
        raise HTTPException(404, "template not found")
    return {"deleted": True}


@router.get("/{copier_id}")
async def get_copier(copier_id: str,
                     user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)]):
    row = copiers_svc.get_copier(db, user["id"], copier_id)
    if not row:
        raise HTTPException(404, "copier not found")
    return {"copier": copiers_svc.serialize_copier(db, row)}


@router.patch("/{copier_id}")
async def update_copier(copier_id: str, body: CopierPatch,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        bus: Annotated[EventBus, Depends(get_bus)]):
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if "followers" in data:
        data["followers"] = [f.model_dump() for f in body.followers]
    try:
        row = copiers_svc.update_copier(db, bus, user["id"], copier_id, data)
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"copier": copiers_svc.serialize_copier(db, row)}


@router.delete("/{copier_id}")
async def delete_copier(copier_id: str,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        bus: Annotated[EventBus, Depends(get_bus)]):
    if not copiers_svc.delete_copier(db, bus, user["id"], copier_id):
        raise HTTPException(404, "copier not found")
    return {"deleted": True}


@router.get("/{copier_id}/logs")
async def copier_logs(copier_id: str,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    try:
        return {"logs": copiers_svc.copier_logs(db, user["id"], copier_id)}
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))


@router.get("/{copier_id}/links")
async def copier_links(copier_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    try:
        return {"links": copiers_svc.links_for_copier(db, user["id"], copier_id)}
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/{copier_id}/pause")
async def timed_pause(copier_id: str, body: CopierPauseIn,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      bus: Annotated[EventBus, Depends(get_bus)]):
    """Quick-pause for N minutes; the copying engine auto-resumes afterwards."""
    try:
        row = copiers_svc.timed_pause(db, bus, user["id"], copier_id, body.minutes)
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"copier": copiers_svc.serialize_copier(db, row)}


@router.post("/{copier_id}/copy-existing")
async def copy_existing(copier_id: str,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engine=Depends(get_engine)):
    """Copy the master's currently-open trades to followers right now
    (TradersConnect: 'copy trades that were already open')."""
    copier = copiers_svc.get_copier(db, user["id"], copier_id)
    if not copier:
        raise HTTPException(404, "copier not found")
    from ..database import now as _now

    db.execute("UPDATE copiers SET status='active', updated_at=? WHERE id=?",
               (_now(), copier_id))
    result = await engine.run_cycle()
    return {"copier_id": copier_id, "cycle": result}
