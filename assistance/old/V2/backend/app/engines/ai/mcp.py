"""MCP tool gateway — pure-JSON tool manifest + guarded dispatch to the hub.

The manifest is served at ``/api/v1/ai/mcp`` so external agents (Claude,
Cursor, alpaca-mcp peers …) can discover and invoke platform capabilities.
No external MCP library is required — tools are plain JSON descriptors and
``invoke`` dispatches against the EngineHub with every engine access guarded
(a missing engine returns a structured error dict, never an exception).
"""
from __future__ import annotations

import asyncio
import contextlib
import inspect
import json

from ...database import new_id, now

TOOL_NAMES = ("list_accounts", "get_portfolio", "read_market", "run_backtest",
              "place_paper_order", "list_strategies", "get_risk_state",
              "send_alert")

_TOOLS: list[dict] = [
    {
        "name": "list_accounts",
        "description": "List every bound broker account (platform, label, "
                       "balance, equity, status).",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_portfolio",
        "description": "Portfolio snapshot for a user: accounts, open "
                       "positions and per-symbol exposure.",
        "input_schema": {
            "type": "object",
            "properties": {"user_id": {"type": "string"}},
            "required": ["user_id"],
        },
    },
    {
        "name": "read_market",
        "description": "Latest OHLCV candles for a symbol/timeframe from the "
                       "data engine cache.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "timeframe": {"type": "string", "default": "1h"},
                "limit": {"type": "integer", "default": 100, "maximum": 1000},
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "run_backtest",
        "description": "Queue a backtest run through the backtest engine.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string"},
                "name": {"type": "string"},
                "symbol": {"type": "string"},
                "timeframe": {"type": "string", "default": "1h"},
                "strategy_ref": {"type": "object"},
            },
            "required": ["user_id", "symbol"],
        },
    },
    {
        "name": "place_paper_order",
        "description": "Place a market order on a PAPER account through the "
                       "execution path (AI guardrails enforced first).",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string"},
                "account_id": {"type": "string"},
                "symbol": {"type": "string"},
                "side": {"type": "string", "enum": ["buy", "sell"]},
                "volume": {"type": "number", "minimum": 0.01},
            },
            "required": ["user_id", "account_id", "symbol", "side", "volume"],
        },
    },
    {
        "name": "list_strategies",
        "description": "List strategies: v2 rule strategies plus Strategy Lab "
                       "strategies for a user.",
        "input_schema": {
            "type": "object",
            "properties": {"user_id": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "get_risk_state",
        "description": "Platform risk state: kill switch, AI guardrails and "
                       "open exposure.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "send_alert",
        "description": "Raise a monitor alert (monitor_alerts + event bus + "
                       "notifications engine when present).",
        "input_schema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "severity": {"type": "string",
                             "enum": ["info", "warning", "critical"],
                             "default": "info"},
                "user_id": {"type": "string"},
            },
            "required": ["subject"],
        },
    },
]


def tools_manifest() -> list[dict]:
    """MCP tool descriptors (name, description, JSON-schema input)."""
    return [dict(t) for t in _TOOLS]


def _err(message: str) -> dict:
    return {"ok": False, "error": message}


def _ok(payload: dict) -> dict:
    return {"ok": True, "result": payload}


# ---------------------------------------------------------------- handlers
def _list_accounts(hub, args: dict) -> dict:
    if hub is None or getattr(hub, "db", None) is None:
        return _err("hub not available")
    rows = hub.db.query("SELECT id,user_id,platform,label,status,currency,"
                        "balance,equity FROM broker_accounts ORDER BY label")
    return _ok({"accounts": [dict(r) for r in rows]})


def _get_portfolio(hub, args: dict) -> dict:
    if hub is None or getattr(hub, "db", None) is None:
        return _err("hub not available")
    user_id = str(args.get("user_id") or "")
    if not user_id:
        return _err("user_id is required")
    accounts = [dict(r) for r in hub.db.query(
        "SELECT id,platform,label,status,balance,equity FROM broker_accounts "
        "WHERE user_id=? ORDER BY label", (user_id,))]
    positions = [dict(r) for r in hub.db.query(
        "SELECT id,account_id,symbol,side,volume,open_price,current_price,"
        "profit FROM positions WHERE user_id=? AND status='open'", (user_id,))]
    exposure: dict[str, float] = {}
    for p in positions:
        exposure[p["symbol"]] = exposure.get(p["symbol"], 0.0) + float(p["volume"])
    return _ok({"accounts": accounts, "open_positions": positions,
                "exposure": exposure,
                "floating_pnl": round(sum(float(p["profit"]) for p in positions), 2)})


def _read_market(hub, args: dict) -> dict:
    data = getattr(hub, "data", None) if hub is not None else None
    if data is None:
        return _err("data engine not available")
    symbol = str(args.get("symbol") or "")
    if not symbol:
        return _err("symbol is required")
    try:
        limit = max(1, min(1000, int(args.get("limit") or 100)))
    except (TypeError, ValueError):
        limit = 100
    fn = getattr(data, "latest", None)
    if not callable(fn):
        return _err("data engine does not expose latest()")
    candles = fn(symbol, str(args.get("timeframe") or "1h"), limit)
    return _ok({"symbol": symbol, "candles": candles})


async def _run_backtest(hub, args: dict) -> dict:
    bt = getattr(hub, "backtest", None) if hub is not None else None
    if bt is None:
        return _err("backtest engine not available")
    create = getattr(bt, "create_backtest", None) or getattr(bt, "create", None)
    run = getattr(bt, "run_backtest", None) or getattr(bt, "run", None)
    if not callable(create) or not callable(run):
        return _err("backtest engine interface not recognized")
    try:
        row = create(
            user_id=str(args.get("user_id") or ""),
            name=str(args.get("name") or "MCP backtest"),
            symbol=str(args.get("symbol") or ""),
            timeframe=str(args.get("timeframe") or "1h"),
            strategy_ref=args.get("strategy_ref") or {},
        )
        run_id = row.get("id") if isinstance(row, dict) else row
        result = run(run_id)
        if inspect.isawaitable(result):  # async engine: run to completion
            result = await result
        return _ok({"run_id": run_id, "result": result})
    except Exception as exc:  # noqa: BLE001 — structured error for the agent
        return _err(f"backtest dispatch failed: {type(exc).__name__}: {exc}")


async def _place_paper_order(hub, args: dict) -> dict:
    if hub is None or getattr(hub, "db", None) is None:
        return _err("hub not available")
    user_id = str(args.get("user_id") or "")
    account_id = str(args.get("account_id") or "")
    if not user_id or not account_id:
        return _err("user_id and account_id are required")
    account = hub.db.one("SELECT * FROM broker_accounts WHERE id=? AND user_id=?",
                         (account_id, user_id))
    if account is None:
        return _err("account not found")
    if account["platform"] != "paper":
        return _err("MCP ordering is limited to paper accounts during beta")
    try:
        volume = float(args.get("volume") or 0.0)
    except (TypeError, ValueError):
        volume = 0.0
    symbol = str(args.get("symbol") or "").upper()
    side = str(args.get("side") or "").lower()

    # guardrails first (AI engine when present, defaults otherwise)
    ai = getattr(hub, "ai", None)
    guard = getattr(ai, "guardrails", None) if ai is not None else None
    if guard is not None:
        check = guard.check({"symbol": symbol, "size": volume, "side": side,
                             "live": False}, {"daily_trades": 0})
        if not check.get("ok"):
            return {"ok": False, "blocked_by": "guardrails",
                    "reasons": check.get("reasons", [])}

    from ...services import trading  # shared service layer (lazy import)

    try:
        result = await trading.place_order(
            hub.db, hub.bus, hub.brokers, user_id, account_id,
            symbol=symbol, side=side, volume=volume, source="ai", hub=hub)
        return _ok({"order": result.get("order"),
                    "position": result.get("position")})
    except Exception as exc:  # noqa: BLE001 — structured error for the agent
        return _err(f"order placement failed: {type(exc).__name__}: {exc}")


def _list_strategies(hub, args: dict) -> dict:
    if hub is None or getattr(hub, "db", None) is None:
        return _err("hub not available")
    params: list = []
    sql = "SELECT id,name,status,symbols,updated_at FROM strategies WHERE 1=1"
    if args.get("user_id"):
        sql += " AND user_id=?"
        params.append(str(args["user_id"]))
    strategies = [dict(r) for r in hub.db.query(sql + " ORDER BY name", params)]
    lab: list[dict] = []
    with contextlib.suppress(Exception):
        sql2 = "SELECT id,name,kind,status,symbol,timeframe FROM lab_strategies WHERE 1=1"
        params2: list = []
        if args.get("user_id"):
            sql2 += " AND user_id=?"
            params2.append(str(args["user_id"]))
        lab = [dict(r) for r in hub.db.query(sql2 + " ORDER BY name", params2)]
    return _ok({"strategies": strategies, "lab_strategies": lab})


def _get_risk_state(hub, args: dict) -> dict:
    if hub is None or getattr(hub, "db", None) is None:
        return _err("hub not available")
    kill_switch = hub.db.get_state("kill_switch") == "1"
    guardrails: dict = {}
    ai = getattr(hub, "ai", None)
    guard = getattr(ai, "guardrails", None) if ai is not None else None
    if guard is not None:
        with contextlib.suppress(Exception):
            guardrails = guard.load()
    row = hub.db.one("SELECT COUNT(*) AS n, COALESCE(SUM(profit),0) AS p FROM "
                     "positions WHERE status='open'")
    return _ok({
        "kill_switch": kill_switch,
        "guardrails": guardrails,
        "open_positions": int(row["n"]) if row else 0,
        "floating_pnl": round(float(row["p"] or 0.0), 2) if row else 0.0,
    })


async def _send_alert(hub, args: dict) -> dict:
    if hub is None or getattr(hub, "db", None) is None:
        return _err("hub not available")
    subject = str(args.get("subject") or "").strip()
    if not subject:
        return _err("subject is required")
    severity = str(args.get("severity") or "info")
    if severity not in ("info", "warning", "critical"):
        severity = "info"
    user_id = args.get("user_id")
    body = str(args.get("body") or "")
    alert_id = new_id()
    hub.db.execute(
        "INSERT INTO monitor_alerts(user_id,severity,source,code,message,payload,"
        "created_at) VALUES(?,?,?,?,?,?,?)",
        (user_id, severity, "engine", "mcp.alert", subject,
         hub.db.j({"body": body}), now()),
    )
    hub.bus.emit(user_id, "monitor.alert", {"severity": severity, "source": "mcp",
                                            "code": "mcp.alert", "message": subject})
    # best-effort routing through the notifications engine when present
    notif = getattr(hub, "notifications", None) if hub is not None else None
    if notif is not None and hasattr(notif, "send"):
        with contextlib.suppress(Exception):
            result = notif.send(user_id, subject, body)
            if inspect.isawaitable(result):  # async sender — await it
                await result
    return _ok({"alert_id": alert_id, "severity": severity})


_HANDLERS = {
    "list_accounts": _list_accounts,
    "get_portfolio": _get_portfolio,
    "read_market": _read_market,
    "run_backtest": _run_backtest,
    "place_paper_order": _place_paper_order,
    "list_strategies": _list_strategies,
    "get_risk_state": _get_risk_state,
    "send_alert": _send_alert,
}


async def invoke_async(tool: str, args: dict | None = None, hub=None) -> dict:
    """Dispatch an MCP tool call against the hub (guarded, never raises).

    Async-first: handlers that need engine coroutines are awaited here.
    Use this from async contexts (API endpoints, engines) and :func:`invoke`
    from synchronous ones (tests, scripts).
    """
    if not isinstance(args, dict):
        args = {}
    handler = _HANDLERS.get(str(tool or ""))
    if handler is None:
        return _err(f"unknown tool '{tool}' (available: {', '.join(TOOL_NAMES)})")
    try:
        result = handler(hub, args)
        if inspect.isawaitable(result):
            result = await result
        return result
    except Exception as exc:  # noqa: BLE001 — structured errors for agents
        return _err(f"{type(exc).__name__}: {exc}")


def invoke(tool: str, args: dict | None = None, hub=None) -> dict:
    """Synchronous :func:`invoke_async` bridge (tests + sync callers).

    Must not be called from inside a running event loop — use
    ``invoke_async`` there instead.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(invoke_async(tool, args, hub))
    raise RuntimeError(
        "mcp.invoke() called from a running event loop — await mcp.invoke_async()")


def to_json(manifest: list[dict] | None = None) -> str:
    """Manifest serialized as JSON (served verbatim at /api/v1/ai/mcp)."""
    return json.dumps(manifest if manifest is not None else tools_manifest(),
                      indent=2)
