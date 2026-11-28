"""Trading router — orders + positions (manual trading + copier legs)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_bus, get_brokers, get_current_user, get_db
from ..events import EventBus
from ..schemas import CloseIn, ModifyIn, OrderIn
from ..services import trading

router = APIRouter(tags=["trading"])


@router.get("/orders")
async def list_orders(user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      account_id: str | None = None, status: str | None = None,
                      limit: int = 100, offset: int = 0):
    return {"orders": trading.list_orders(db, user["id"], account_id, status, limit, offset)}


@router.post("/orders", status_code=201)
async def place_order(body: OrderIn,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      bus: Annotated[EventBus, Depends(get_bus)],
                      brokers: Annotated[dict, Depends(get_brokers)]):
    try:
        result = await trading.place_order(
            db, bus, brokers, user["id"], body.account_id,
            symbol=body.symbol, side=body.side, volume=body.volume,
            order_type=body.order_type, price=body.price, sl=body.sl, tp=body.tp,
            deviation=body.deviation, comment=body.comment,
            client_order_id=body.client_order_id, source="manual",
        )
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
    if result.get("risk_blocked"):
        return {"order": result["order"], "position": None, "duplicate": False,
                "risk_blocked": True, "risk": result["risk"]}
    status_code = 200 if result.get("duplicate") else 201
    return {**result, "_status": status_code}


@router.get("/positions")
async def list_positions(user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         account_id: str | None = None, status: str = "open",
                         limit: int = 200, offset: int = 0):
    return {"positions": trading.list_positions(db, user["id"], account_id, status, limit, offset)}


@router.post("/positions/{position_id}/close")
async def close_position(position_id: str, body: CloseIn,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         bus: Annotated[EventBus, Depends(get_bus)],
                         brokers: Annotated[dict, Depends(get_brokers)]):
    try:
        pos = await trading.close_position(db, bus, brokers, user["id"], position_id,
                                           body.volume)
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"position": pos}


@router.post("/positions/{position_id}/modify")
async def modify_position(position_id: str, body: ModifyIn,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)],
                          bus: Annotated[EventBus, Depends(get_bus)],
                          brokers: Annotated[dict, Depends(get_brokers)]):
    if body.sl is None and body.tp is None:
        raise HTTPException(400, "sl and/or tp required")
    try:
        pos = await trading.modify_position(db, bus, brokers, user["id"], position_id,
                                            body.sl, body.tp)
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"position": pos}


@router.post("/positions/{position_id}/reverse")
async def reverse_position(position_id: str,
                           user: Annotated[dict, Depends(get_current_user)],
                           db: Annotated[Database, Depends(get_db)],
                           bus: Annotated[EventBus, Depends(get_bus)],
                           brokers: Annotated[dict, Depends(get_brokers)]):
    try:
        return await trading.reverse_position(db, bus, brokers, user["id"], position_id)
    except trading.TradingError as exc:
        raise HTTPException(exc.status, str(exc))
