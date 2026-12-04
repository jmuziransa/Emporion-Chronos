"""Automation router — no-code trigger rules + run history.

Rules CRUD is table-backed; the one-shot dry-run test goes through the
automation engine (503 when it failed to load).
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

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])

METRICS = ("daily_drawdown_pct", "daily_pnl", "open_positions", "equity",
           "engine_status", "time_utc_hhmm", "news_window")
OPS = (">", "<", ">=", "<=", "==", "!=")
ACTION_TYPES = ("close_all", "pause_copier", "set_kill_switch", "notify",
                "pause_engine")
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
    d["trigger"] = Database.pj(d.get("trigger"), {})
    d["actions"] = Database.pj(d.get("actions"), [])
    return d


def _get_rule(db: Database, user_id: str, rule_id: str):
    row = db.one("SELECT * FROM automation_rules WHERE id=? AND user_id=?",
                 (rule_id, user_id))
    if row is None:
        raise HTTPException(404, "rule not found")
    return row


class TriggerIn(BaseModel):
    metric: str
    op: str = ">"
    value: float | str | bool = 0


class ActionIn(BaseModel):
    type: str
    model_config = {"extra": "allow"}


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    trigger: TriggerIn
    actions: list[ActionIn] = Field(min_length=1)
    cooldown_sec: int = 300
    enabled: bool = True


class RulePatch(BaseModel):
    name: str | None = None
    trigger: TriggerIn | None = None
    actions: list[ActionIn] | None = None
    cooldown_sec: int | None = None
    enabled: bool | None = None


def _validate(rule: RuleIn | RulePatch) -> None:
    if rule.trigger is not None:
        if rule.trigger.metric not in METRICS:
            raise HTTPException(422, f"metric must be one of {METRICS}")
        if rule.trigger.op not in OPS:
            raise HTTPException(422, f"op must be one of {OPS}")
    if getattr(rule, "actions", None):
        for action in rule.actions:
            if action.type not in ACTION_TYPES:
                raise HTTPException(422, f"action type must be one of {ACTION_TYPES}")


@router.get("/rules")
async def list_rules(user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)]):
    rows = db.query(
        "SELECT * FROM automation_rules WHERE user_id=? ORDER BY created_at DESC",
        (user["id"],))
    return {"ok": True, "rules": [_row_out(r) for r in rows], "total": len(rows)}


@router.post("/rules", status_code=201)
async def create_rule(body: RuleIn,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    _validate(body)
    rid = new_id()
    db.execute(
        "INSERT INTO automation_rules(id,user_id,name,trigger,actions,"
        "cooldown_sec,enabled,last_run,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (rid, user["id"], body.name,
         db.j(body.trigger.model_dump()),
         db.j([a.model_dump() for a in body.actions]),
         body.cooldown_sec, 1 if body.enabled else 0, None, now()),
    )
    return {"ok": True, "rule": _row_out(_get_rule(db, user["id"], rid))}


@router.patch("/rules/{rule_id}")
async def patch_rule(rule_id: str, body: RulePatch,
                     user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)]):
    _get_rule(db, user["id"], rule_id)
    _validate(body)
    sets, params = [], []
    if body.name is not None:
        sets.append("name=?"); params.append(body.name)
    if body.trigger is not None:
        sets.append("trigger=?"); params.append(db.j(body.trigger.model_dump()))
    if body.actions is not None:
        sets.append("actions=?")
        params.append(db.j([a.model_dump() for a in body.actions]))
    if body.cooldown_sec is not None:
        sets.append("cooldown_sec=?"); params.append(body.cooldown_sec)
    if body.enabled is not None:
        sets.append("enabled=?"); params.append(1 if body.enabled else 0)
    if not sets:
        raise HTTPException(422, "nothing to update")
    params.append(rule_id)
    db.execute(
        f"UPDATE automation_rules SET {', '.join(sets)} WHERE id=? AND user_id=?",
        (*params, user["id"]))
    return {"ok": True, "rule": _row_out(_get_rule(db, user["id"], rule_id))}


@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: str,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    _get_rule(db, user["id"], rule_id)
    db.execute("DELETE FROM automation_rules WHERE id=?", (rule_id,))
    return {"ok": True, "deleted": rule_id}


@router.post("/rules/{rule_id}/test")
async def test_rule(rule_id: str,
                    user: Annotated[dict, Depends(get_current_user)],
                    db: Annotated[Database, Depends(get_db)],
                    engines: Annotated[EngineHub, Depends(get_engines)]):
    """Evaluate the rule ONCE against current metrics — dry-run (no actions)."""
    row = _get_rule(db, user["id"], rule_id)
    automation = engines.automation
    if automation is None:
        return _unavailable()
    result = await _call(automation, ("test_rule", "evaluate", "dry_run"), rule_id)
    if result is _UNSET:
        result = await _call(automation, ("test_rule", "evaluate", "dry_run"), row)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"result": result}
    return {"ok": True, "rule_id": rule_id, **out}


@router.get("/runs")
async def runs(user: Annotated[dict, Depends(get_current_user)],
               db: Annotated[Database, Depends(get_db)],
               rule_id: str | None = None, limit: int = 100,
               offset: int = 0):
    sql = ("SELECT r.*, u.name AS rule_name FROM automation_runs r "
           "JOIN automation_rules u ON u.id=r.rule_id WHERE r.user_id=?")
    params: list[Any] = [user["id"]]
    if rule_id:
        sql += " AND r.rule_id=?"
        params.append(rule_id)
    sql += " ORDER BY r.created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    out = []
    for r in rows:
        d = dict(r)
        d["actions_taken"] = Database.pj(d.get("actions_taken"), [])
        out.append(d)
    return {"ok": True, "runs": out, "total": len(out)}
