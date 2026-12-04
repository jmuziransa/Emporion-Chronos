"""Strategies router — rule-driven strategies hooked to a main account.

When the hooked account leads a group, the strategy trades FOR the group:
its fills on the leader are copied to every member by the group copier.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database, now
from ..deps import get_bus, get_current_user, get_db
from ..events import EventBus
from ..schemas import StrategyIn, StrategyPatch

router = APIRouter(prefix="/strategies", tags=["strategies"])

_ALLOWED_STATUSES = ("active", "paused")


def _serialize(db: Database, row) -> dict:
    return {
        "id": row["id"], "name": row["name"], "description": row["description"],
        "account_id": row["account_id"], "group_id": row["group_id"],
        "symbols": db.pj(row["symbols"], []),
        "rules": db.pj(row["rules"], {}),
        "risk": db.pj(row["risk"], {}),
        "execution": db.pj(row["execution"], {}),
        "status": row["status"], "last_signal_at": row["last_signal_at"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def _own_strategy(db: Database, user_id: str, strategy_id: str):
    row = db.one("SELECT * FROM strategies WHERE id=? AND user_id=?", (strategy_id, user_id))
    if not row:
        raise HTTPException(404, "strategy not found")
    return row


def _own_account(db: Database, user_id: str, account_id: str):
    row = db.one("SELECT id FROM broker_accounts WHERE id=? AND user_id=?", (account_id, user_id))
    if not row:
        raise HTTPException(404, "account not found")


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
async def list_strategies(user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    rows = db.query("SELECT * FROM strategies WHERE user_id=? ORDER BY created_at DESC",
                    (user["id"],))
    return {"strategies": [_serialize(db, r) for r in rows]}


@router.post("", status_code=201)
async def create_strategy(body: StrategyIn,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)],
                          bus: Annotated[EventBus, Depends(get_bus)]):
    _ensure_plan(user, db, "strategies")
    _own_account(db, user["id"], body.account_id)
    symbols = [s.upper().strip() for s in body.symbols if s.strip()]
    if not symbols:
        raise HTTPException(400, "at least one symbol required")
    sid = __import__("uuid").uuid4().hex
    db.execute(
        "INSERT INTO strategies(id,user_id,name,description,account_id,group_id,symbols,rules,"
        "risk,execution,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, user["id"], body.name, body.description, body.account_id, body.group_id,
         db.j(symbols), db.j(body.rules), db.j(body.risk), db.j(body.execution),
         "active" if body.start_active else "paused", now(), now()),
    )
    bus.emit(user["id"], "strategy.created", {"strategy_id": sid, "name": body.name})
    return {"strategy": _serialize(db, _own_strategy(db, user["id"], sid))}


@router.get("/{strategy_id}")
async def get_strategy(strategy_id: str, user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    return {"strategy": _serialize(db, _own_strategy(db, user["id"], strategy_id))}


@router.patch("/{strategy_id}")
async def update_strategy(strategy_id: str, body: StrategyPatch,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    row = _own_strategy(db, user["id"], strategy_id)
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if "account_id" in fields:
        _own_account(db, user["id"], fields["account_id"])
    if "status" in fields and fields["status"] not in _ALLOWED_STATUSES:
        raise HTTPException(400, "status must be active or paused")
    if "symbols" in fields:
        fields["symbols"] = db.j([s.upper().strip() for s in fields["symbols"] if s.strip()])
    for key in ("rules", "risk", "execution"):
        if key in fields:
            fields[key] = db.j(fields[key])
    if fields:
        sets = ", ".join(f"{k}=?" for k in fields)
        db.execute(f"UPDATE strategies SET {sets}, updated_at=? WHERE id=?",
                   (*fields.values(), now(), strategy_id))
    return {"strategy": _serialize(db, _own_strategy(db, user["id"], strategy_id))}


@router.delete("/{strategy_id}", status_code=204)
async def delete_strategy(strategy_id: str, user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    _own_strategy(db, user["id"], strategy_id)
    db.execute("DELETE FROM strategies WHERE id=?", (strategy_id,))


@router.post("/{strategy_id}/start")
async def start_strategy(strategy_id: str, user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         bus: Annotated[EventBus, Depends(get_bus)]):
    _own_strategy(db, user["id"], strategy_id)
    db.execute("UPDATE strategies SET status='active', updated_at=? WHERE id=?",
               (now(), strategy_id))
    bus.emit(user["id"], "strategy.started", {"strategy_id": strategy_id})
    return {"strategy": _serialize(db, _own_strategy(db, user["id"], strategy_id))}


@router.post("/{strategy_id}/stop")
async def stop_strategy(strategy_id: str, user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)]):
    _own_strategy(db, user["id"], strategy_id)
    db.execute("UPDATE strategies SET status='paused', updated_at=? WHERE id=?",
               (now(), strategy_id))
    return {"strategy": _serialize(db, _own_strategy(db, user["id"], strategy_id))}


@router.get("/{strategy_id}/signals")
async def strategy_signals(strategy_id: str, user: Annotated[dict, Depends(get_current_user)],
                           db: Annotated[Database, Depends(get_db)],
                           limit: int = 50, offset: int = 0):
    _own_strategy(db, user["id"], strategy_id)
    rows = db.query(
        "SELECT * FROM strategy_signals WHERE strategy_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
        (strategy_id, limit, offset))
    total = db.one("SELECT COUNT(*) AS n FROM strategy_signals WHERE strategy_id=?",
                   (strategy_id,))
    return {"signals": [dict(r) for r in rows], "total": total["n"] if total else 0}
