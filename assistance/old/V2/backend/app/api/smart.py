"""Smart orders router — trailing stops, TP ladders, TWAP schedules.

Smart Order Routing & Trailing Orders:
  * trailing stop-loss: SL trails the price once in profit
  * take-profit ladders: staged partial closes at ascending profit rungs
  * TWAP: slice a large order across a time window to minimise slippage
"""
from __future__ import annotations

import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub
from ..engines.core.models import ExecutionIntent
from ..events import EventBus
from ..deps import get_bus
from ..schemas import SmartOrderIn, TwapIn
from ..services import trading

router = APIRouter(prefix="/smart-orders", tags=["smart-orders"])


def _serialize(db: Database, row) -> dict:
    return {
        "id": row["id"], "account_id": row["account_id"], "position_id": row["position_id"],
        "kind": row["kind"], "config": db.pj(row["config"], {}),
        "state": db.pj(row["state"], {}), "status": row["status"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


@router.get("")
async def list_smart_orders(user: Annotated[dict, Depends(get_current_user)],
                            db: Annotated[Database, Depends(get_db)],
                            status: str | None = None, limit: int = 100, offset: int = 0):
    sql = "SELECT * FROM smart_orders WHERE user_id=?"
    params: list = [user["id"]]
    if status:
        sql += " AND status=?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    total = db.one("SELECT COUNT(*) AS n FROM smart_orders WHERE user_id=?", (user["id"],))
    return {"smart_orders": [_serialize(db, r) for r in rows],
            "total": total["n"] if total else 0}


@router.post("", status_code=201)
async def attach_smart_order(body: SmartOrderIn,
                             user: Annotated[dict, Depends(get_current_user)],
                             db: Annotated[Database, Depends(get_db)],
                             engines: Annotated[EngineHub, Depends(get_engines)]):
    try:
        created = engines.execution.attach(user["id"], body.position_id, body.kind, body.config)
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
    row = db.one("SELECT * FROM smart_orders WHERE id=?", (created["id"],))
    return {"smart_order": _serialize(db, row)}


@router.post("/twap", status_code=201)
async def submit_twap(body: TwapIn,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      engines: Annotated[EngineHub, Depends(get_engines)]):
    intent = ExecutionIntent(
        user_id=user["id"], account_id=body.account_id,
        symbol=body.symbol.upper(), side=body.side.lower(), volume=body.volume,
        sl=body.sl, tp=body.tp, comment=body.comment or "EC-TWAP",
        client_order_id=f"ec-twap-api-{int(time.time() * 1000)}",
        source="manual",
        execution={"mode": "twap", "slices": body.slices, "window_sec": body.window_sec},
    )
    try:
        result = await engines.execution.submit(intent)
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
    return result


@router.get("/{smart_order_id}")
async def get_smart_order(smart_order_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    row = db.one("SELECT * FROM smart_orders WHERE id=? AND user_id=?",
                 (smart_order_id, user["id"]))
    if not row:
        raise HTTPException(404, "smart order not found")
    return {"smart_order": _serialize(db, row)}


@router.post("/{smart_order_id}/cancel")
async def cancel_smart_order(smart_order_id: str,
                             user: Annotated[dict, Depends(get_current_user)],
                             db: Annotated[Database, Depends(get_db)],
                             engines: Annotated[EngineHub, Depends(get_engines)]):
    try:
        return await engines.execution.cancel(user["id"], smart_order_id)
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
