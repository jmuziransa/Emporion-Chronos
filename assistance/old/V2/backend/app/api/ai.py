"""AI router — agent committee, MCP gateway, guardrails.

Committee runs and tool invocations go through the ai engine (503 when it
failed to load); the agent registry and MCP tools manifest fall back to the
static contract data (arch section 3.5) so agents/Claude can discover the
surface before the engine boots.
"""
from __future__ import annotations

import inspect

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..database import Database
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])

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


# static contract data (arch 3.5) — fallbacks when the engine is not loaded
STATIC_AGENTS: list[dict[str, Any]] = [
    {"id": "fundamental", "name": "Fundamental Analyst",
     "stance": None,
     "description": "Macro/economic context, rate path, seasonals"},
    {"id": "technical", "name": "Technical Analyst",
     "description": "Trend, momentum, structure from candles + indicators"},
    {"id": "sentiment", "name": "Sentiment Analyst",
     "description": "Fear&greed, news lexicon scores, positioning"},
    {"id": "quant", "name": "Quant Analyst",
     "description": "Factor exposures, stats (z-scores, half-life), backtests"},
    {"id": "risk", "name": "Risk Manager",
     "description": "Position sizing, guardrails, veto power over verdicts"},
]

STATIC_MCP_MANIFEST: dict[str, Any] = {
    "server": "emporion-chronos",
    "url": "/api/v1/ai/mcp",
    "protocol": "mcp",
    "tools": [
        {"name": "list_accounts", "description": "List broker accounts",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "get_portfolio", "description": "Open positions + exposure",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "read_market", "description": "Latest candles for a symbol",
         "input_schema": {"type": "object", "properties": {
             "symbol": {"type": "string"}, "timeframe": {"type": "string"},
             "limit": {"type": "integer"}}}},
        {"name": "run_backtest", "description": "Run a backtest by id",
         "input_schema": {"type": "object", "properties": {
             "backtest_id": {"type": "string"}}}},
        {"name": "place_paper_order",
         "description": "Place an order on a paper account (guardrail-checked)",
         "input_schema": {"type": "object", "properties": {
             "account_id": {"type": "string"}, "symbol": {"type": "string"},
             "side": {"type": "string"}, "volume": {"type": "number"}}}},
        {"name": "list_strategies", "description": "List lab strategies",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "get_risk_state", "description": "Kill switch + guardrails",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "send_alert", "description": "Send a notification",
         "input_schema": {"type": "object", "properties": {
             "subject": {"type": "string"}, "body": {"type": "string"}}}},
    ],
}

DEFAULT_GUARDRAILS: dict[str, Any] = {
    "max_order_size": 10.0,
    "max_daily_trades": 50,
    "symbol_whitelist": [],
    "live_requires_approval": True,
}


# ------------------------------------------------------------------ committee
class CommitteeIn(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    context: dict[str, Any] = Field(default_factory=dict)


@router.post("/committee/run")
async def committee_run(body: CommitteeIn,
                        user: Annotated[dict, Depends(get_current_user)],
                        engines: Annotated[EngineHub, Depends(get_engines)]):
    """5-analyst committee, 2 debate rounds, weighted verdict + risk veto."""
    ai = engines.ai
    if ai is None:
        return _unavailable()
    result = await _call(ai, ("run_committee", "committee", "run"), body.topic,
                   body.context)
    if result is _UNSET:
        result = await _call(ai, ("run_committee", "committee", "run"),
                       topic=body.topic, context=body.context)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"result": result}
    return {"ok": True, "topic": body.topic, **out}


@router.get("/agents")
async def agents(user: Annotated[dict, Depends(get_current_user)],
                 engines: Annotated[EngineHub, Depends(get_engines)]):
    ai = engines.ai
    if ai is not None:
        result = await _call(ai, ("agents", "agents_info", "list_agents", "describe"))
        if isinstance(result, (list, tuple)) and result:
            return {"ok": True, "agents": [dict(a) for a in result],
                    "source": "engine"}
    return {"ok": True, "agents": STATIC_AGENTS, "source": "static"}


@router.get("/runs")
async def runs(user: Annotated[dict, Depends(get_current_user)],
               db: Annotated[Database, Depends(get_db)],
               limit: int = 50, offset: int = 0):
    rows = db.query(
        "SELECT * FROM ai_committee_runs WHERE user_id=? ORDER BY created_at DESC "
        "LIMIT ? OFFSET ?", (user["id"], limit, offset))
    out = []
    for r in rows:
        d = dict(r)
        d["context"] = Database.pj(d.get("context"), {})
        d["verdict"] = Database.pj(d.get("verdict"), {})
        d["rounds"] = Database.pj(d.get("rounds"), [])
        out.append(d)
    return {"ok": True, "runs": out, "total": len(out)}


# ----------------------------------------------------------------- MCP gateway
@router.get("/mcp")
async def mcp_manifest(user: Annotated[dict, Depends(get_current_user)],
                       engines: Annotated[EngineHub, Depends(get_engines)]):
    """MCP tools manifest (ours) — Claude/Cursor consume this directly."""
    ai = engines.ai
    if ai is not None:
        result = await _call(ai, ("tools_manifest", "mcp_manifest", "manifest"))
        if isinstance(result, (list, tuple)) and result:
            return {"ok": True, **STATIC_MCP_MANIFEST, "tools": [dict(t) for t in result],
                    "source": "engine"}
        if isinstance(result, dict) and result.get("tools"):
            return {"ok": True, **result, "source": "engine"}
    return {"ok": True, **STATIC_MCP_MANIFEST, "source": "static"}


class ToolInvokeIn(BaseModel):
    args: dict[str, Any] = Field(default_factory=dict)


@router.post("/mcp/tools/{tool}/invoke")
async def mcp_invoke(tool: str, body: ToolInvokeIn,
                     user: Annotated[dict, Depends(get_current_user)],
                     engines: Annotated[EngineHub, Depends(get_engines)]):
    known = {t["name"] for t in STATIC_MCP_MANIFEST["tools"]}
    if tool not in known:
        raise HTTPException(404, f"unknown MCP tool '{tool}'")
    ai = engines.ai
    if ai is None:
        return _unavailable()
    result = await _call(ai, ("invoke_tool_async", "invoke_tool",
                              "call_tool", "execute_tool"),
                   tool, body.args)
    if result is _UNSET:
        result = await _call(ai, ("invoke_tool_async", "invoke_tool",
                                    "call_tool", "execute_tool"),
                   tool=tool, args=body.args)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"result": result}
    return {"ok": True, "tool": tool, **out}


# ------------------------------------------------------------------ guardrails
@router.get("/guardrails")
async def get_guardrails(user: Annotated[dict, Depends(get_current_user)],
                         engines: Annotated[EngineHub, Depends(get_engines)]):
    """Hard caps agents/automations cannot override."""
    ai = engines.ai
    if ai is not None:
        result = await _call(ai, ("get_guardrails", "guardrails_state"))
        if not isinstance(result, dict) or not result:
            guard = getattr(ai, "guardrails", None)   # Guardrails instance (property)
            if guard is not None:
                result = await _call(guard, ("load", "get", "to_dict"))
        if isinstance(result, dict) and result:
            return {"ok": True, "guardrails": result, "source": "engine"}
    return {"ok": True, "guardrails": DEFAULT_GUARDRAILS, "source": "default"}


class GuardrailsIn(BaseModel):
    max_order_size: float | None = None
    max_daily_trades: int | None = None
    symbol_whitelist: list[str] | None = None
    live_requires_approval: bool | None = None


@router.put("/guardrails")
async def put_guardrails(body: GuardrailsIn,
                         user: Annotated[dict, Depends(get_current_user)],
                         engines: Annotated[EngineHub, Depends(get_engines)]):
    ai = engines.ai
    if ai is None:
        return _unavailable()
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    result = await _call(ai, ("set_guardrails", "update_guardrails"), payload)
    if result is _UNSET:
        guard = getattr(ai, "guardrails", None)      # Guardrails instance (property)
        if guard is not None:
            result = await _call(guard, ("save", "set", "update"), payload)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"updated": bool(result)}
    return {"ok": True, **out}
