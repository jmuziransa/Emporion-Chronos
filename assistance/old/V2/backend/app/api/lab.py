"""Strategy Lab router — builder/code/webhook/external strategies.

Reads/writes prefer the lab engine when it is loaded (it owns secret hashing
for webhook strategies and signal routing) and fall back to direct table
access otherwise.  Domain operations that CANNOT be table-backed (activate,
dry-run test, webhook ingest, EA/Pine import) require the engine and return
503 when it failed to load.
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

router = APIRouter(prefix="/api/v1/lab", tags=["lab"])

KINDS = ("builder", "code", "webhook", "external")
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


def _row_out(row) -> dict:
    d = dict(row)
    d["config"] = Database.pj(d.get("config"), {})
    return d


def _get_strategy(db: Database, user_id: str, strategy_id: str):
    row = db.one("SELECT * FROM lab_strategies WHERE id=? AND user_id=?",
                 (strategy_id, user_id))
    if row is None:
        raise HTTPException(404, "strategy not found")
    return row


# ------------------------------------------------------------- strategies CRUD
class StrategyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str = "builder"
    language: str = "python"
    config: dict[str, Any] = Field(default_factory=dict)
    code: str | None = None
    symbol: str | None = None
    timeframe: str = "1h"


class StrategyPatch(BaseModel):
    name: str | None = None
    config: dict[str, Any] | None = None
    code: str | None = None
    symbol: str | None = None
    timeframe: str | None = None
    status: str | None = None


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


@router.get("/strategies")
async def list_strategies(user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)],
                          engines: Annotated[EngineHub, Depends(get_engines)],
                          status: str | None = None, limit: int = 200,
                          offset: int = 0):
    lab = engines.lab
    if lab is not None:
        result = await _call(lab, ("list_strategies",), user["id"], status)
        if isinstance(result, list):
            return {"ok": True, "strategies": result[:limit], "total": len(result)}
    sql = "SELECT * FROM lab_strategies WHERE user_id=?"
    params: list[Any] = [user["id"]]
    if status:
        sql += " AND status=?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    total = db.one("SELECT COUNT(*) AS n FROM lab_strategies WHERE user_id=?",
                   (user["id"],))
    return {"ok": True, "strategies": [_row_out(r) for r in rows],
            "total": total["n"] if total else 0}


@router.post("/strategies", status_code=201)
async def create_strategy(body: StrategyIn,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)],
                          engines: Annotated[EngineHub, Depends(get_engines)]):
    _ensure_plan(user, db, "strategies")
    if body.kind not in KINDS:
        raise HTTPException(422, f"kind must be one of {KINDS}")
    lab = engines.lab
    if lab is not None:
        try:
            result = await _call(lab, ("create_strategy",),
                           user["id"], body.name, body.kind, body.config,
                           body.code, body.symbol, body.timeframe, body.language)
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        if isinstance(result, dict):
            return {"ok": True, "strategy": result}
    # table-backed fallback (webhook secrets should be pre-hashed by callers)
    sid = new_id()
    ts = now()
    db.execute(
        "INSERT INTO lab_strategies(id,user_id,name,kind,language,config,code,"
        "status,paper_account_id,symbol,timeframe,last_run_at,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, user["id"], body.name, body.kind, body.language,
         db.j(body.config), body.code, "draft", None, body.symbol,
         body.timeframe, None, ts, ts),
    )
    row = db.one("SELECT * FROM lab_strategies WHERE id=?", (sid,))
    return {"ok": True, "strategy": _row_out(row)}


@router.get("/strategies/{strategy_id}")
async def get_strategy(strategy_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    return {"ok": True, "strategy": _row_out(_get_strategy(db, user["id"], strategy_id))}


@router.patch("/strategies/{strategy_id}")
async def patch_strategy(strategy_id: str, body: StrategyPatch,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         engines: Annotated[EngineHub, Depends(get_engines)]):
    _get_strategy(db, user["id"], strategy_id)      # ownership check
    if body.status is not None and body.status not in ("draft", "active", "paused"):
        raise HTTPException(422, "status must be draft|active|paused")
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    lab = engines.lab
    if lab is not None and fields:
        try:
            result = await _call(lab, ("update_strategy",), strategy_id, fields)
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        if isinstance(result, dict):
            return {"ok": True, "strategy": result}
    sets, params = [], []
    for key in ("name", "symbol", "timeframe", "status"):
        value = fields.get(key)
        if value is not None:
            sets.append(f"{key}=?")
            params.append(value)
    if fields.get("config") is not None:
        sets.append("config=?")
        params.append(db.j(fields["config"]))
    if fields.get("code") is not None:
        sets.append("code=?")
        params.append(fields["code"])
    if sets:
        sets.append("updated_at=?")
        params.append(now())
        params.append(strategy_id)
        db.execute(
            f"UPDATE lab_strategies SET {', '.join(sets)} WHERE id=? AND user_id=?",
            (*params, user["id"]))
    return {"ok": True, "strategy": _row_out(_get_strategy(db, user["id"], strategy_id))}


@router.delete("/strategies/{strategy_id}")
async def delete_strategy(strategy_id: str,
                          user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)],
                          engines: Annotated[EngineHub, Depends(get_engines)]):
    _get_strategy(db, user["id"], strategy_id)
    lab = engines.lab
    if lab is not None:
        await _call(lab, ("delete_strategy",), strategy_id)
    else:
        db.execute("DELETE FROM lab_strategies WHERE id=?", (strategy_id,))
    return {"ok": True, "deleted": strategy_id}


# ------------------------------------------------------------- lifecycle + test
@router.post("/strategies/{strategy_id}/activate")
async def activate_strategy(strategy_id: str,
                            user: Annotated[dict, Depends(get_current_user)],
                            db: Annotated[Database, Depends(get_db)],
                            engines: Annotated[EngineHub, Depends(get_engines)]):
    _get_strategy(db, user["id"], strategy_id)
    lab = engines.lab
    if lab is None:
        return _unavailable()
    result = await _call(lab, ("activate", "activate_strategy", "set_active"), strategy_id)
    if result is _UNSET:
        return _unavailable()
    row = db.one("SELECT * FROM lab_strategies WHERE id=?", (strategy_id,))
    return {"ok": True, "result": result, "strategy": _row_out(row) if row else None}


@router.post("/strategies/{strategy_id}/deactivate")
async def deactivate_strategy(strategy_id: str,
                              user: Annotated[dict, Depends(get_current_user)],
                              db: Annotated[Database, Depends(get_db)],
                              engines: Annotated[EngineHub, Depends(get_engines)]):
    _get_strategy(db, user["id"], strategy_id)
    lab = engines.lab
    if lab is None:
        return _unavailable()
    result = await _call(lab, ("deactivate", "deactivate_strategy", "set_paused"), strategy_id)
    if result is _UNSET:
        return _unavailable()
    row = db.one("SELECT * FROM lab_strategies WHERE id=?", (strategy_id,))
    return {"ok": True, "result": result, "strategy": _row_out(row) if row else None}


@router.post("/strategies/{strategy_id}/test")
async def test_strategy(strategy_id: str,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engines: Annotated[EngineHub, Depends(get_engines)]):
    """Dry-run: evaluate on the latest candles, return the intents (no orders)."""
    row = _get_strategy(db, user["id"], strategy_id)
    lab = engines.lab
    if lab is None:
        return _unavailable()
    result = await _call(lab, ("test_strategy", "test", "dry_run", "evaluate"),
                   strategy_id)
    if result is _UNSET:
        result = await _call(lab, ("test_strategy", "test", "dry_run", "evaluate"), row)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"intents": result}
    return {"ok": True, "strategy_id": strategy_id, **out}


# ------------------------------------------------------------------- webhooks
class WebhookIn(BaseModel):
    model_config = {"extra": "allow"}     # TradingView alerts carry extra keys

    secret: str | None = None
    passphrase: str | None = None         # TradingView compat


@router.post("/webhook")
async def webhook(body: WebhookIn,
                  engines: Annotated[EngineHub, Depends(get_engines)]):
    """PUBLIC endpoint (no auth) — secret-authenticated strategy webhooks.

    Accepts ``{"secret": ..., "symbol", "side", "price", "size", "type"}``
    and TradingView's ``{"passphrase": ..., "action", "ticker"}`` shape.  The
    lab engine validates the secret against the stored hash and records the
    signal.
    """
    lab = engines.lab
    if lab is None:
        return _unavailable()
    payload = body.model_dump(exclude_none=True)
    result = await _call(lab, ("ingest_webhook", "ingest", "webhook"), payload)
    if result is _UNSET and hasattr(lab, "webhooks"):
        result = await _call(lab.webhooks, ("ingest",), payload)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"accepted": bool(result)}
    return {"ok": bool(out.get("ok", True)), **out}


# -------------------------------------------------------------------- signals
@router.get("/signals")
async def signals(user: Annotated[dict, Depends(get_current_user)],
                  db: Annotated[Database, Depends(get_db)],
                  engines: Annotated[EngineHub, Depends(get_engines)],
                  strategy_id: str | None = None, limit: int = 200,
                  offset: int = 0):
    lab = engines.lab
    if lab is not None and not strategy_id:
        result = await _call(lab, ("list_signals",), user["id"], limit)
        if isinstance(result, list):
            return {"ok": True, "signals": result, "total": len(result)}
    sql = "SELECT * FROM lab_signals WHERE user_id=?"
    params: list[Any] = [user["id"]]
    if strategy_id:
        sql += " AND strategy_id=?"
        params.append(strategy_id)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    out = []
    for r in rows:
        d = dict(r)
        d["meta"] = Database.pj(d.get("meta"), {})
        out.append(d)
    return {"ok": True, "signals": out, "total": len(out)}


# -------------------------------------------------------------------- runners
class RunnerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    endpoint_url: str = Field(min_length=1)
    token: str | None = None


@router.get("/runners")
async def list_runners(user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       engines: Annotated[EngineHub, Depends(get_engines)]):
    lab = engines.lab
    if lab is not None:
        result = await _call(lab, ("list_runners",), user["id"])
        if isinstance(result, list):
            return {"ok": True, "runners": result, "total": len(result)}
    rows = db.query("SELECT * FROM srp_runners WHERE user_id=? ORDER BY created_at DESC",
                    (user["id"],))
    return {"ok": True, "runners": [dict(r) for r in rows], "total": len(rows)}


@router.post("/runners", status_code=201)
async def create_runner(body: RunnerIn,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engines: Annotated[EngineHub, Depends(get_engines)]):
    lab = engines.lab
    if lab is not None:
        try:
            result = await _call(lab, ("register_runner",),
                           user["id"], body.name, body.endpoint_url, body.token)
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        if isinstance(result, dict):
            return {"ok": True, "runner": result}
    rid = new_id()
    db.execute(
        "INSERT INTO srp_runners(id,user_id,name,endpoint_url,token,status,"
        "last_seen,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (rid, user["id"], body.name, body.endpoint_url, body.token,
         "unknown", None, now()),
    )
    row = db.one("SELECT * FROM srp_runners WHERE id=?", (rid,))
    return {"ok": True, "runner": dict(row)}


@router.delete("/runners/{runner_id}")
async def delete_runner(runner_id: str,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engines: Annotated[EngineHub, Depends(get_engines)]):
    row = db.one("SELECT * FROM srp_runners WHERE id=? AND user_id=?",
                 (runner_id, user["id"]))
    if row is None:
        raise HTTPException(404, "runner not found")
    lab = engines.lab
    if lab is not None:
        await _call(lab, ("delete_runner",), runner_id)
    else:
        db.execute("DELETE FROM srp_runners WHERE id=?", (runner_id,))
    return {"ok": True, "deleted": runner_id}


# ------------------------------------------------------------------- importers
class ImportIn(BaseModel):
    text: str = Field(min_length=1, description="EA source / Pine script text")


@router.post("/import/ea")
async def import_ea(body: ImportIn,
                    user: Annotated[dict, Depends(get_current_user)],
                    engines: Annotated[EngineHub, Depends(get_engines)]):
    """Best-effort static parse of an MQL EA -> builder-config draft."""
    lab = engines.lab
    if lab is None:
        return _unavailable()
    result = await _call(lab, ("import_ea",), body.text)
    if result is _UNSET and hasattr(lab, "importers"):
        result = await _call(lab.importers, ("import_ea",), body.text)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"draft": result}
    return {"ok": True, **out}


@router.post("/import/pine")
async def import_pine(body: ImportIn,
                      user: Annotated[dict, Depends(get_current_user)],
                      engines: Annotated[EngineHub, Depends(get_engines)]):
    """Best-effort static parse of a Pine script -> builder-config draft."""
    lab = engines.lab
    if lab is None:
        return _unavailable()
    result = await _call(lab, ("import_pine",), body.text)
    if result is _UNSET and hasattr(lab, "importers"):
        result = await _call(lab.importers, ("import_pine",), body.text)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"draft": result}
    return {"ok": True, **out}
