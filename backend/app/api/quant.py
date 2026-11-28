"""Quant research router — factor jobs, pairs analysis, ML quick-train.

Jobs CRUD is table-backed; execution goes through the quant engine (503 when
it failed to load).  The factors catalog falls back to the static contract
list so the UI can render before any engine boots.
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

router = APIRouter(prefix="/api/v1/quant", tags=["quant"])

KINDS = ("factors", "pairs", "ml", "optimize")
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
    d["params"] = Database.pj(d.get("params"), {})
    d["result"] = Database.pj(d.get("result"), {})
    return d


def _get_job(db: Database, user_id: str, job_id: str):
    row = db.one("SELECT * FROM quant_jobs WHERE id=? AND user_id=?",
                 (job_id, user_id))
    if row is None:
        raise HTTPException(404, "job not found")
    return row


# ------------------------------------------------------------------- jobs CRUD
class JobIn(BaseModel):
    kind: str
    params: dict[str, Any] = Field(default_factory=dict)


@router.get("/jobs")
async def list_jobs(user: Annotated[dict, Depends(get_current_user)],
                    db: Annotated[Database, Depends(get_db)],
                    engines: Annotated[EngineHub, Depends(get_engines)],
                    kind: str | None = None, limit: int = 100,
                    offset: int = 0):
    quant = engines.quant
    if quant is not None and not kind:
        result = await _call(quant, ("list_jobs",), user["id"], limit)
        if isinstance(result, list):
            return {"ok": True, "jobs": result, "total": len(result)}
    sql = "SELECT * FROM quant_jobs WHERE user_id=?"
    params: list[Any] = [user["id"]]
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    total = db.one("SELECT COUNT(*) AS n FROM quant_jobs WHERE user_id=?",
                   (user["id"],))
    return {"ok": True, "jobs": [_row_out(r) for r in rows],
            "total": total["n"] if total else 0}


@router.post("/jobs", status_code=201)
async def create_job(body: JobIn,
                     user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)],
                     engines: Annotated[EngineHub, Depends(get_engines)]):
    if body.kind not in KINDS:
        raise HTTPException(422, f"kind must be one of {KINDS}")
    quant = engines.quant
    if quant is not None:
        try:
            jid = await _call(quant, ("create_job",),
                              user["id"], body.kind, body.params)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if isinstance(jid, str) and jid:
            job = await _call(quant, ("get_job",), jid)
            if isinstance(job, dict):
                return {"ok": True, "job": job}
        if isinstance(jid, dict):
            return {"ok": True, "job": jid}
    jid = new_id()
    db.execute(
        "INSERT INTO quant_jobs(id,user_id,kind,params,status,result,created_at,"
        "finished_at) VALUES(?,?,?,?,?,?,?,?)",
        (jid, user["id"], body.kind, db.j(body.params), "queued", "{}", now(), None),
    )
    row = db.one("SELECT * FROM quant_jobs WHERE id=?", (jid,))
    return {"ok": True, "job": _row_out(row)}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str,
                  user: Annotated[dict, Depends(get_current_user)],
                  db: Annotated[Database, Depends(get_db)]):
    return {"ok": True, "job": _row_out(_get_job(db, user["id"], job_id))}


@router.post("/jobs/{job_id}/run")
async def run_job(job_id: str,
                  user: Annotated[dict, Depends(get_current_user)],
                  db: Annotated[Database, Depends(get_db)],
                  engines: Annotated[EngineHub, Depends(get_engines)]):
    row = _get_job(db, user["id"], job_id)
    quant = engines.quant
    if quant is None:
        return _unavailable()
    result = await _call(quant, ("run", "run_job", "execute"), job_id)
    if result is _UNSET:
        result = await _call(quant, ("run", "run_job", "execute"), row)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"result": result}
    fresh = db.one("SELECT * FROM quant_jobs WHERE id=?", (job_id,))
    return {"ok": True, "job": _row_out(fresh) if fresh else None, **out}


@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str,
                     user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)],
                     engines: Annotated[EngineHub, Depends(get_engines)]):
    """Delete a quant job (parity with backtests/lab/marketplace DELETE)."""
    _get_job(db, user["id"], job_id)  # 404s when missing/foreign
    quant = engines.quant
    if quant is None or not quant.delete_job(job_id):
        db.execute("DELETE FROM quant_jobs WHERE id=?", (job_id,))
    return {"ok": True, "deleted": job_id}


# -------------------------------------------------------------- factors catalog
# Static contract list (mirrors engines/quant/factors.py) — used as fallback
# when the quant engine is not loaded.
FACTOR_CATALOG: list[dict[str, str]] = [
    {"id": "momentum_3", "name": "Momentum (3)", "group": "momentum",
     "description": "3-bar return"},
    {"id": "momentum_6", "name": "Momentum (6)", "group": "momentum",
     "description": "6-bar return"},
    {"id": "momentum_12", "name": "Momentum (12)", "group": "momentum",
     "description": "12-bar return"},
    {"id": "mean_reversion_zscore_5", "name": "Mean reversion (5d z-score)",
     "group": "mean_reversion", "description": "5-bar z-score of close"},
    {"id": "volatility_20", "name": "Volatility (20d std)",
     "group": "volatility", "description": "20-bar return std"},
    {"id": "volume_ratio_20", "name": "Volume (20d ratio)",
     "group": "volume", "description": "volume / 20-bar mean volume"},
    {"id": "seasonal_dow", "name": "Seasonal (day of week)",
     "group": "seasonal", "description": "day-of-week effect"},
    {"id": "seasonal_month", "name": "Seasonal (month)",
     "group": "seasonal", "description": "month-of-year effect"},
]


@router.get("/factors/catalog")
async def factors_catalog(user: Annotated[dict, Depends(get_current_user)],
                          engines: Annotated[EngineHub, Depends(get_engines)]):
    quant = engines.quant
    if quant is not None:
        result = await _call(quant, ("factors_catalog", "catalog", "factor_catalog"))
        if isinstance(result, (list, tuple)) and result:
            return {"ok": True, "factors": [dict(f) for f in result],
                    "source": "engine"}
    return {"ok": True, "factors": FACTOR_CATALOG, "source": "static"}


# --------------------------------------------------------------- pairs analyze
class PairsIn(BaseModel):
    symbol_a: str = Field(min_length=1)
    symbol_b: str = Field(min_length=1)
    timeframe: str = "1h"


@router.post("/pairs/analyze")
async def pairs_analyze(body: PairsIn,
                        user: Annotated[dict, Depends(get_current_user)],
                        engines: Annotated[EngineHub, Depends(get_engines)]):
    """Spread / z-score / half-life / cointegration for a symbol pair."""
    quant = engines.quant
    if quant is None:
        return _unavailable()
    params = {"symbol_a": body.symbol_a, "symbol_b": body.symbol_b,
              "timeframe": body.timeframe}
    # direct pairs method first ...
    result = await _call(quant, ("pairs_analyze", "analyze_pairs", "run_pairs"),
                         body.symbol_a, body.symbol_b, body.timeframe)
    if result is _UNSET:
        result = await _call(quant, ("pairs_analyze", "analyze_pairs", "run_pairs"),
                             **params)
    # ... else run it as a quant job through the engine's public surface
    if result is _UNSET:
        jid = await _call(quant, ("create_job",), user["id"], "pairs", params)
        if isinstance(jid, str) and jid:
            run_out = await _call(quant, ("run", "run_job", "execute"), jid)
            job = await _call(quant, ("get_job",), jid)
            if isinstance(job, dict):
                return {"ok": True, "job_id": jid, "timeframe": body.timeframe,
                        "symbol_a": body.symbol_a, "symbol_b": body.symbol_b,
                        "result": job.get("result", {}), "job": job}
            if isinstance(run_out, dict):
                return {"ok": True, "job_id": jid, **run_out}
        return _unavailable()
    out = result if isinstance(result, dict) else {"result": result}
    return {"ok": True,
            "symbol_a": body.symbol_a, "symbol_b": body.symbol_b,
            "timeframe": body.timeframe, **out}
