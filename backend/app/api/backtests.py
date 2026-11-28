"""Backtests router — test-before-you-trade runs.

List/create/read/delete are table-backed; running (and its metrics) is the
backtest engine's job — POST /{id}/run returns 503 when the engine failed
to load.  Result/trades/equity read the stored artifacts.
"""
from __future__ import annotations

import inspect

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..database import Database, new_id, now
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/backtests", tags=["backtests"])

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


def _get_backtest(db: Database, user_id: str, backtest_id: str):
    row = db.one("SELECT * FROM backtests WHERE id=? AND user_id=?",
                 (backtest_id, user_id))
    if row is None:
        raise HTTPException(404, "backtest not found")
    return row


def _summary(row) -> dict:
    """Light listing view — skip the heavy JSON blobs."""
    d = dict(row)
    d.pop("equity_curve", None)
    d.pop("trades", None)
    d["metrics"] = Database.pj(d.get("metrics"), {})
    return d


class BacktestIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    strategy_ref: dict[str, Any] = Field(default_factory=dict)
    symbol: str
    timeframe: str = "1h"
    start_ts: str | None = None
    end_ts: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


@router.get("")
async def list_backtests(user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         engines: Annotated[EngineHub, Depends(get_engines)],
                         status: str | None = None, limit: int = 100,
                         offset: int = 0):
    backtest_engine = engines.backtest
    if backtest_engine is not None and not status:
        result = await _call(backtest_engine, ("list", "list_backtests"),
                             user["id"], limit)
        if isinstance(result, list):
            return {"ok": True, "backtests": result, "total": len(result)}
    sql = "SELECT * FROM backtests WHERE user_id=?"
    params: list[Any] = [user["id"]]
    if status:
        sql += " AND status=?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    total = db.one("SELECT COUNT(*) AS n FROM backtests WHERE user_id=?",
                   (user["id"],))
    return {"ok": True, "backtests": [_summary(r) for r in rows],
            "total": total["n"] if total else 0}


@router.post("", status_code=201)
async def create_backtest(body: BacktestIn,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)],
                          engines: Annotated[EngineHub, Depends(get_engines)]):
    backtest_engine = engines.backtest
    if backtest_engine is not None:
        bid = await _call(backtest_engine, ("create", "create_backtest"),
                          user_id=user["id"], name=body.name, symbol=body.symbol,
                          timeframe=body.timeframe,
                          strategy_ref=body.strategy_ref, config=body.config,
                          start_ts=body.start_ts, end_ts=body.end_ts)
        if isinstance(bid, str) and bid:
            fresh = db.one("SELECT * FROM backtests WHERE id=? AND user_id=?",
                           (bid, user["id"]))
            if fresh is not None:
                return {"ok": True, "backtest": _summary(fresh)}
        if isinstance(bid, dict):
            return {"ok": True, "backtest": bid}
    bid = new_id()
    db.execute(
        "INSERT INTO backtests(id,user_id,name,strategy_ref,symbol,timeframe,"
        "start_ts,end_ts,config,status,progress,metrics,equity_curve,trades,"
        "robustness,log,created_at,finished_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (bid, user["id"], body.name, db.j(body.strategy_ref), body.symbol,
         body.timeframe, body.start_ts, body.end_ts, db.j(body.config),
         "queued", 0.0, "{}", "[]", "[]", "{}", None, now(), None),
    )
    row = db.one("SELECT * FROM backtests WHERE id=?", (bid,))
    return {"ok": True, "backtest": _summary(row)}


@router.get("/{backtest_id}")
async def get_backtest(backtest_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    return {"ok": True, "backtest": _summary(_get_backtest(db, user["id"], backtest_id))}


@router.delete("/{backtest_id}")
async def delete_backtest(backtest_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    _get_backtest(db, user["id"], backtest_id)
    db.execute("DELETE FROM backtests WHERE id=?", (backtest_id,))
    return {"ok": True, "deleted": backtest_id}


@router.post("/{backtest_id}/run")
async def run_backtest(backtest_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       engines: Annotated[EngineHub, Depends(get_engines)]):
    row = _get_backtest(db, user["id"], backtest_id)
    backtest = engines.backtest
    if backtest is None:
        return _unavailable()
    result = await _call(backtest, ("run", "run_backtest", "execute"), backtest_id)
    if result is _UNSET:
        result = await _call(backtest, ("run", "run_backtest", "execute"), row)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"result": result}
    fresh = db.one("SELECT * FROM backtests WHERE id=?", (backtest_id,))
    return {"ok": True, "backtest": _summary(fresh) if fresh else None, **out}


@router.get("/{backtest_id}/result")
async def backtest_result(backtest_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    row = _get_backtest(db, user["id"], backtest_id)
    return {
        "ok": True,
        "id": backtest_id,
        "status": row["status"],
        "metrics": Database.pj(row["metrics"], {}),
        "robustness": Database.pj(row["robustness"], {}),
        "log": row["log"],
    }


@router.get("/{backtest_id}/trades")
async def backtest_trades(backtest_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    row = _get_backtest(db, user["id"], backtest_id)
    return {"ok": True, "id": backtest_id,
            "trades": Database.pj(row["trades"], [])}


@router.get("/{backtest_id}/equity")
async def backtest_equity(backtest_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    row = _get_backtest(db, user["id"], backtest_id)
    return {"ok": True, "id": backtest_id,
            "points": Database.pj(row["equity_curve"], [])}
