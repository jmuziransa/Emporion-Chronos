"""Copiers router — full TradersConnect-parity copier management."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_bus, get_brokers, get_current_user, get_db, get_engine
from ..events import EventBus
from ..schemas import CopierIn, CopierPatch
from ..services import copiers as copiers_svc
from ..services.copiers import CopierError

router = APIRouter(prefix="/copiers", tags=["copiers"])


@router.get("")
async def list_copiers(user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    return {"copiers": copiers_svc.list_copiers(db, user["id"])}


@router.post("", status_code=201)
async def create_copier(body: CopierIn,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        bus: Annotated[EventBus, Depends(get_bus)]):
    data = body.model_dump()
    data["followers"] = [f.model_dump() for f in body.followers]
    try:
        row = copiers_svc.create_copier(db, bus, user["id"], data)
    except CopierError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"copier": copiers_svc.serialize_copier(db, row)}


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
