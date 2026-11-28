"""Billing router — plans, subscription, invoices, usage (all zero in beta).

Reads are table-backed (with engine preference when loaded); subscribing is
a billing-engine operation (503 when it failed to load).  Every amount is
0.00 during beta — fields exist, values zero.
"""
from __future__ import annotations

import inspect

from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..database import Database
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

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


def _period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


@router.get("/plans")
async def plans(user: Annotated[dict, Depends(get_current_user)],
                db: Annotated[Database, Depends(get_db)],
                engines: Annotated[EngineHub, Depends(get_engines)]):
    """Available plans (free / pro / enterprise — all $0 during beta)."""
    billing = engines.billing
    if billing is not None:
        result = await _call(billing, ("ensure_plans", "list_plans", "plans"))
        if isinstance(result, (list, tuple)) and result:
            return {"ok": True, "plans": [dict(p) for p in result]}
    rows = db.query("SELECT * FROM billing_plans WHERE active=1 ORDER BY price_monthly")
    out = []
    for r in rows:
        d = dict(r)
        d["limits"] = Database.pj(d.get("limits"), {})
        out.append(d)
    return {"ok": True, "plans": out, "total": len(out)}


@router.get("/subscription")
async def subscription(user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       engines: Annotated[EngineHub, Depends(get_engines)]):
    billing = engines.billing
    if billing is not None:
        result = await _call(billing, ("subscription", "current", "get_subscription",
                                 "current_subscription"), user["id"])
        if result is _UNSET:
            result = await _call(billing, ("subscription", "current", "get_subscription"),
                           user_id=user["id"])
        if isinstance(result, dict):
            return {"ok": True, "subscription": result}
    row = db.one(
        "SELECT s.*, p.code AS plan_code, p.name AS plan_name, p.limits AS plan_limits "
        "FROM billing_subscriptions s JOIN billing_plans p ON p.id=s.plan_id "
        "WHERE s.user_id=? AND s.status='active' ORDER BY s.started_at DESC LIMIT 1",
        (user["id"],))
    if row is None:
        return {"ok": True, "subscription": None}
    d = dict(row)
    d["plan_limits"] = Database.pj(d.get("plan_limits"), {})
    return {"ok": True, "subscription": d}


class SubscribeIn(BaseModel):
    plan_code: str


@router.post("/subscribe")
async def subscribe(body: SubscribeIn,
                    user: Annotated[dict, Depends(get_current_user)],
                    db: Annotated[Database, Depends(get_db)],
                    engines: Annotated[EngineHub, Depends(get_engines)]):
    billing = engines.billing
    if billing is not None:
        await _call(billing, ("ensure_plans",))      # idempotent plan bootstrap
    plan = db.one("SELECT * FROM billing_plans WHERE code=?", (body.plan_code,))
    if plan is None:
        raise HTTPException(404, f"unknown plan '{body.plan_code}'")
    if billing is None:
        return _unavailable()
    result = await _call(billing, ("subscribe",), user["id"], body.plan_code)
    if result is _UNSET:
        result = await _call(billing, ("subscribe",), body.plan_code)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"subscribed": bool(result)}
    return {"ok": True, **out}


@router.get("/invoices")
async def invoices(user: Annotated[dict, Depends(get_current_user)],
                   db: Annotated[Database, Depends(get_db)],
                   limit: int = 50, offset: int = 0):
    rows = db.query(
        "SELECT * FROM billing_invoices WHERE user_id=? "
        "ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (user["id"], limit, offset))
    return {"ok": True, "invoices": [dict(r) for r in rows], "total": len(rows)}


@router.get("/usage")
async def usage(user: Annotated[dict, Depends(get_current_user)],
                db: Annotated[Database, Depends(get_db)],
                engines: Annotated[EngineHub, Depends(get_engines)]):
    """Usage counters (api_calls / backtest_runs / copier_trades) for the
    current period."""
    period = _period()
    billing = engines.billing
    if billing is not None:
        result = await _call(billing, ("usage",), user["id"])
        if isinstance(result, dict) and result:
            return {"ok": True, "period": period,
                    "usage": [{"metric": k, "value": v}
                              for k, v in result.items()],
                    "counters": result}
    rows = db.query(
        "SELECT metric, value FROM billing_usage WHERE user_id=? AND period=? "
        "ORDER BY metric", (user["id"], period))
    counters = {r["metric"]: r["value"] for r in rows}
    return {"ok": True, "period": period,
            "usage": [{"metric": k, "value": v} for k, v in counters.items()],
            "counters": counters}


@router.get("/summary")
async def summary(user: Annotated[dict, Depends(get_current_user)],
                  db: Annotated[Database, Depends(get_db)],
                  engines: Annotated[EngineHub, Depends(get_engines)]):
    """Settings-page summary: plan + limits + usage."""
    billing = engines.billing
    if billing is not None:
        result = await _call(billing, ("summary",), user["id"])
        if result is _UNSET:
            result = await _call(billing, ("summary",), user_id=user["id"])
        if isinstance(result, dict) and result:
            return {"ok": True, **result}
    sub = db.one(
        "SELECT s.id AS sub_id, s.status, p.code, p.name, p.limits "
        "FROM billing_subscriptions s JOIN billing_plans p ON p.id=s.plan_id "
        "WHERE s.user_id=? AND s.status='active' ORDER BY s.started_at DESC LIMIT 1",
        (user["id"],))
    period = _period()
    rows = db.query("SELECT metric, value FROM billing_usage WHERE user_id=? AND period=?",
                    (user["id"], period))
    counters = {r["metric"]: r["value"] for r in rows}
    return {
        "ok": True,
        "period": period,
        "plan": {"code": sub["code"], "name": sub["name"],
                 "limits": Database.pj(sub["limits"], {})} if sub else None,
        "subscription_status": sub["status"] if sub else "none",
        "usage": counters,
        "beta": True,
        "note": "all amounts are 0.00 during beta",
    }
