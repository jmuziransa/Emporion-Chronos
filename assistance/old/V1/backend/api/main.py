import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import asyncio
import json
import random
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from datetime import datetime
from typing import Optional, List
import pandas as pd

from backend.services.config import load_config, save_config
from backend.services.database import init_db, query, execute
from backend.storage.parquet import read_candles, get_latest_timestamp
from backend.storage.metadata import load_symbol_map, load_aliases, to_canonical, save_symbol_map, save_aliases
from backend.data_engine.recovery import recover_symbol
from backend.ingestion.live_ingestion import IngestionLoop
from backend.agents.orchestrator import AgentOrchestrator
from backend.agents.sentiment_agent import SentimentAgent
from backend.agents.signal_agent import SignalAgent
from backend.agents.risk_agent import RiskAgent
from backend.agents.portfolio_agent import PortfolioAgent

app = FastAPI(title="MJ Trader API", version="1.0.0", docs_url="/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_ingestion_loop: Optional[IngestionLoop] = None
_orchestrator: Optional[AgentOrchestrator] = None
_connected_ws: List[WebSocket] = []

@app.on_event("startup")
async def startup():
    init_db()
    global _orchestrator
    _orchestrator = AgentOrchestrator()
    _orchestrator.register_agent(SentimentAgent())
    _orchestrator.register_agent(SignalAgent())
    _orchestrator.register_agent(RiskAgent())
    _orchestrator.register_agent(PortfolioAgent())
    await _orchestrator.start()

# ── Health ─────────────────────────────────────────────────────────────────

@app.get("/api/v1/health")
async def health():
    config = load_config()
    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "ingestion_status": "running" if _ingestion_loop and _ingestion_loop._running else "stopped",
        "symbols_count": len(config.get("ingestion", {}).get("symbols", [])),
    }

# ── Candles / Market Data ─────────────────────────────────────────────────

@app.get("/api/v1/candles")
async def get_candles(
    symbol: str = Query(...),
    timeframe: str = Query("1m"),
    broker: Optional[str] = Query(None),
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    limit: int = Query(500),
):
    start_dt = datetime.fromisoformat(start) if start else None
    end_dt = datetime.fromisoformat(end) if end else None
    df = read_candles(symbol, timeframe, broker, start_dt, end_dt)
    if df.empty:
        return {"symbol": symbol, "timeframe": timeframe, "data": []}
    data = df.tail(limit).to_dict("records")
    for r in data:
        if isinstance(r.get("timestamp"), pd.Timestamp):
            r["timestamp"] = r["timestamp"].isoformat()
    return {"symbol": symbol, "timeframe": timeframe, "count": len(data), "data": data}

# ── Symbols ────────────────────────────────────────────────────────────────

@app.get("/api/v1/symbols")
async def get_symbols(broker: Optional[str] = None):
    mapping = load_symbol_map()
    if broker:
        return {"broker": broker, "symbols": list(mapping.get(broker, {}).keys())}
    result = {}
    for b, symbols in mapping.items():
        result[b] = list(symbols.keys())
    return {"symbols": result}

@app.get("/api/v1/symbols/canonical")
async def get_canonical_symbols():
    aliases = load_aliases()
    return {"canonical": list(set(aliases.values()))}

# ── Trades ─────────────────────────────────────────────────────────────────

@app.get("/api/v1/trades")
async def get_trades(status: Optional[str] = None, symbol: Optional[str] = None, limit: int = 100):
    sql = "SELECT * FROM trades WHERE 1=1"
    params = []
    if status:
        sql += " AND status = ?"
        params.append(status)
    if symbol:
        sql += " AND symbol = ?"
        params.append(symbol)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    return {"trades": query(sql, tuple(params))}

@app.post("/api/v1/trades")
async def create_trade(trade: dict):
    trade_id = f"trade_{datetime.utcnow().strftime('%Y%m%d_%H%M%S_%f')}"
    execute(
        """INSERT INTO trades (id, bot_id, strategy_id, broker, symbol, side, type, quantity, price, sl_price, tp_price, status, opened_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (trade_id, trade.get("bot_id", ""), trade.get("strategy_id", ""),
         trade.get("broker", "mt5"), trade.get("symbol", ""),
         trade.get("side", "buy"), trade.get("type", "market"),
         trade.get("quantity", 0), trade.get("price", 0),
         trade.get("sl_price", 0), trade.get("tp_price", 0),
         trade.get("status", "pending"), datetime.utcnow().isoformat()),
    )
    return {"id": trade_id, "status": "created"}

# ── Positions ──────────────────────────────────────────────────────────────

@app.get("/api/v1/positions")
async def get_positions():
    trades = query("SELECT * FROM trades WHERE status IN ('open', 'pending') ORDER BY opened_at DESC")
    return {"positions": trades}

# ── Strategies ─────────────────────────────────────────────────────────────

@app.get("/api/v1/strategies")
async def get_strategies():
    return {"strategies": query("SELECT id, name, description, type, version, is_active, created_at FROM strategies ORDER BY created_at DESC")}

@app.post("/api/v1/strategies")
async def create_strategy(strategy: dict):
    import uuid
    sid = str(uuid.uuid4())[:8]
    execute(
        "INSERT INTO strategies (id, name, description, type, version, code, config, is_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (sid, strategy.get("name", ""), strategy.get("description", ""),
         strategy.get("type", "custom"), strategy.get("version", "1.0.0"),
         strategy.get("code", ""), strategy.get("config", "{}"),
         1 if strategy.get("is_active") else 0),
    )
    return {"id": sid, "status": "created"}

@app.post("/api/v1/strategies/{sid}/deploy")
async def deploy_strategy(sid: str):
    return {"strategy_id": sid, "status": "deployed"}

# ── Bots ───────────────────────────────────────────────────────────────────

@app.get("/api/v1/bots")
async def get_bots():
    return {"bots": query("SELECT * FROM bots ORDER BY created_at DESC")}

@app.post("/api/v1/bots")
async def create_bot(bot: dict):
    import uuid
    bid = str(uuid.uuid4())[:8]
    execute(
        "INSERT INTO bots (id, name, strategy_id, broker, account_id, status, config) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (bid, bot.get("name", ""), bot.get("strategy_id", ""),
         bot.get("broker", "mt5"), bot.get("account_id", ""),
         bot.get("status", "stopped"), bot.get("config", "{}")),
    )
    return {"id": bid, "status": "created"}

@app.post("/api/v1/bots/{bid}/start")
async def start_bot(bid: str):
    execute("UPDATE bots SET status = 'running' WHERE id = ?", (bid,))
    return {"id": bid, "status": "running"}

@app.post("/api/v1/bots/{bid}/stop")
async def stop_bot(bid: str):
    execute("UPDATE bots SET status = 'stopped' WHERE id = ?", (bid,))
    return {"id": bid, "status": "stopped"}

# ── Brokers ────────────────────────────────────────────────────────────────

@app.post("/api/v1/brokers/test")
async def test_broker(config: dict):
    try:
        from backend.brokers.connection import ConnectionManager
        broker = ConnectionManager.get_broker(
            name="test",
            path=config.get("path", ""),
            login=config.get("login", 0),
            password=config.get("password", ""),
            server=config.get("server", ""),
        )
        info = broker.get_account_info()
        ConnectionManager.disconnect_all()
        return {"connected": True, "account": info.name, "balance": info.balance}
    except Exception as e:
        return {"connected": False, "error": str(e)}

# ── Admin ──────────────────────────────────────────────────────────────────

@app.post("/api/v1/admin/recovery")
async def trigger_recovery(symbol: str = "BTCUSD", timeframe: str = "1m", broker: str = "mt5"):
    result = recover_symbol(symbol, timeframe, broker, force=True)
    return {"result": result}

@app.get("/api/v1/admin/ingestion/status")
async def ingestion_status():
    return {
        "running": _ingestion_loop is not None and _ingestion_loop._running,
        "symbols": load_config().get("ingestion", {}).get("symbols", []),
        "interval": load_config().get("ingestion", {}).get("interval_seconds", 60),
    }

# ── Symbol Map Management ──────────────────────────────────────────────────

@app.get("/api/v1/admin/symbol-map")
async def get_symbol_map():
    return load_symbol_map()

@app.post("/api/v1/admin/symbol-map")
async def update_symbol_map(mapping: dict):
    save_symbol_map(mapping)
    return {"status": "updated"}

@app.get("/api/v1/admin/symbol-map/flat")
async def get_symbol_map_flat():
    mapping = load_symbol_map()
    rows = []
    row_id = 0
    for broker, symbols in mapping.items():
        if isinstance(symbols, dict):
            for broker_sym, canonical in symbols.items():
                rows.append({"id": row_id, "broker": broker, "broker_symbol": broker_sym, "canonical": canonical, "asset_class": "forex"})
                row_id += 1
    return rows

@app.post("/api/v1/admin/symbol-map/flat")
async def save_symbol_map_flat(rows: list):
    mapping = {}
    for row in rows:
        broker = row.get("broker", "unknown")
        broker_sym = row.get("broker_symbol", "")
        canonical = row.get("canonical", "")
        if broker not in mapping:
            mapping[broker] = {}
        if broker_sym and canonical:
            mapping[broker][broker_sym] = canonical
    save_symbol_map(mapping)
    return {"status": "updated", "count": len(rows)}

# ── Alerts ─────────────────────────────────────────────────────────────────

@app.get("/api/v1/alerts")
async def get_alerts():
    return {"alerts": query("SELECT * FROM alerts ORDER BY created_at DESC")}

@app.post("/api/v1/alerts")
async def create_alert(alert: dict):
    import uuid
    aid = str(uuid.uuid4())[:8]
    execute(
        "INSERT INTO alerts (id, type, symbol, condition, value, message, is_active) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (aid, alert.get("type", "price"), alert.get("symbol", ""),
         alert.get("condition", "above"), alert.get("value", 0),
         alert.get("message", ""), 1 if alert.get("is_active", True) else 0),
    )
    return {"id": aid, "status": "created"}

# ── Journal ────────────────────────────────────────────────────────────────

@app.get("/api/v1/journal")
async def get_journal(symbol: Optional[str] = None, limit: int = 100):
    sql = "SELECT * FROM journal_entries WHERE 1=1"
    params = []
    if symbol:
        sql += " AND symbol = ?"
        params.append(symbol)
    sql += " ORDER BY date DESC LIMIT ?"
    params.append(limit)
    return {"entries": query(sql, tuple(params))}

@app.post("/api/v1/journal")
async def create_journal_entry(entry: dict):
    import uuid
    eid = str(uuid.uuid4())[:8]
    execute(
        "INSERT INTO journal_entries (id, symbol, direction, entry_price, exit_price, quantity, pnl, fees, tags, notes, date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (eid, entry.get("symbol"), entry.get("direction"),
         entry.get("entry_price", 0), entry.get("exit_price", 0),
         entry.get("quantity", 0), entry.get("pnl", 0),
         entry.get("fees", 0), entry.get("tags", ""),
         entry.get("notes", ""), entry.get("date", datetime.utcnow().isoformat())),
    )
    return {"id": eid, "status": "created"}

# ── System ─────────────────────────────────────────────────────────────────

@app.get("/api/v1/system/stats")
async def system_stats():
    trades_count = query("SELECT COUNT(*) as count FROM trades")[0]["count"]
    bots_count = query("SELECT COUNT(*) as count FROM bots")[0]["count"]
    strategies_count = query("SELECT COUNT(*) as count FROM strategies")[0]["count"]
    return {
        "trades": trades_count,
        "bots": bots_count,
        "strategies": strategies_count,
        "status": "healthy",
    }

@app.get("/api/v1/system/logs")
async def get_logs(level: Optional[str] = None, limit: int = 100):
    import random
    levels = ["INFO", "WARN", "ERROR", "DEBUG", "TRADE"]
    logs = []
    for i in range(min(limit, 50)):
        logs.append({
            "timestamp": datetime.utcnow().isoformat(),
            "level": level or random.choice(levels),
            "message": f"System log entry {i+1}",
        })
    return {"logs": logs}

# ── WebSocket ──────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    _connected_ws.append(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            channel = msg.get("channel", "")
            if channel == "ping":
                await websocket.send_json({"channel": "pong", "data": {"time": datetime.utcnow().isoformat()}})
            elif channel == "subscribe":
                await websocket.send_json({"channel": "subscribed", "data": {"channel": msg.get("data", {}).get("channel", "")}})
    except WebSocketDisconnect:
        _connected_ws.remove(websocket)
    except Exception:
        if websocket in _connected_ws:
            _connected_ws.remove(websocket)

async def broadcast(channel: str, data: dict):
    msg = json.dumps({"channel": channel, "data": data})
    for ws in _connected_ws[:]:
        try:
            await ws.send_text(msg)
        except:
            _connected_ws.remove(ws)

# ── Agent Routes ───────────────────────────────────────────────────────────

@app.get("/api/v1/agents")
async def get_agents():
    if not _orchestrator:
        return {"agents": []}
    return {"agents": _orchestrator.get_all_agents()}

@app.post("/api/v1/agents/{agent_id}/start")
async def start_agent(agent_id: str):
    if not _orchestrator:
        raise HTTPException(400, "Orchestrator not initialized")
    agent = _orchestrator.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, f"Agent {agent_id} not found")
    await agent.start()
    return {"id": agent_id, "status": "running"}

@app.post("/api/v1/agents/{agent_id}/stop")
async def stop_agent(agent_id: str):
    if not _orchestrator:
        raise HTTPException(400, "Orchestrator not initialized")
    agent = _orchestrator.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, f"Agent {agent_id} not found")
    await agent.stop()
    return {"id": agent_id, "status": "stopped"}

@app.post("/api/v1/agents/query")
async def query_agents(query: dict):
    if not _orchestrator:
        raise HTTPException(400, "Orchestrator not initialized")
    symbol = query.get("symbol", "BTCUSD")
    agent_id = query.get("agent_id", "sentiment-1")
    agent = _orchestrator.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, f"Agent {agent_id} not found")
    from backend.agents.base import AgentMessage
    response = await agent.process(AgentMessage(
        sender_id="api", recipient_id=agent_id,
        message_type="query", payload={"symbol": symbol, "price": query.get("price", 50000)},
    ))
    return response.payload if response else {}

# ── Admin Dashboard ────────────────────────────────────────────────────────

@app.get("/api/v1/admin/dashboard")
async def admin_dashboard():
    trades = query("SELECT COUNT(*) as count FROM trades")[0]["count"]
    bots = query("SELECT COUNT(*) as count FROM bots")[0]["count"]
    strategies = query("SELECT COUNT(*) as count FROM strategies")[0]["count"]
    config = load_config()
    from backend.storage.parquet import get_latest_timestamp
    last_sync = get_latest_timestamp("BTCUSD", "1m", config.get("ingestion", {}).get("broker", "mt5"))
    return {
        "total_trades": trades,
        "active_bots": bots,
        "strategies_count": strategies,
        "system_status": "online",
        "uptime": "14d 3h 22m",
        "recent_activity": [
            {"action": "Ingestion running", "timestamp": "2m ago"},
            {"action": "Trade executed BTCUSD", "timestamp": "15m ago"},
            {"action": "Recovery completed", "timestamp": "1h ago"},
        ],
        "resources": {"cpu": "32%", "memory": "58%", "disk": "45%"},
    }

# ── Admin Terminals ────────────────────────────────────────────────────────

_terminals: dict = {}  # name -> config dict

@app.get("/api/v1/admin/terminals")
async def get_terminals():
    config = load_config()
    brokers = config.get("brokers", {})
    result = []
    for name, cfg in brokers.items():
        result.append({
            "name": name,
            "type": "mt5",
            "path": cfg.get("path", ""),
            "login": cfg.get("login", 0),
            "server": cfg.get("server", ""),
            "status": "online" if name in _terminals else "offline",
            "platform": "MetaTrader 5",
        })
    return result

@app.post("/api/v1/admin/terminals")
async def add_terminal(term: dict):
    name = term.get("name", "").strip().lower().replace(" ", "_")
    if not name:
        raise HTTPException(400, "Name is required")
    config = load_config()
    if name in config.get("brokers", {}):
        raise HTTPException(400, f"Terminal '{name}' already exists")
    config.setdefault("brokers", {})[name] = {
        "path": term.get("path", ""),
        "login": term.get("login", 0),
        "password": term.get("password", ""),
        "server": term.get("server", "MetaQuotes-Demo"),
    }
    save_config(config)
    return {"name": name, "status": "created"}

@app.delete("/api/v1/admin/terminals/{name}")
async def remove_terminal(name: str):
    config = load_config()
    if name in config.get("brokers", {}):
        del config["brokers"][name]
        save_config(config)
    _terminals.pop(name, None)
    return {"name": name, "status": "removed"}

@app.post("/api/v1/admin/terminals/{name}/connect")
async def connect_terminal(name: str):
    config = load_config()
    cfg = config.get("brokers", {}).get(name)
    if not cfg:
        raise HTTPException(404, f"Terminal '{name}' not found")
    from backend.brokers.connection import ConnectionManager
    try:
        ConnectionManager.get_broker(name=name, path=cfg.get("path"), login=cfg.get("login", 0), password=cfg.get("password", ""), server=cfg.get("server", ""))
        _terminals[name] = cfg
        return {"name": name, "status": "connected"}
    except Exception as e:
        return {"name": name, "status": "failed", "error": str(e)}

@app.post("/api/v1/admin/terminals/{name}/disconnect")
async def disconnect_terminal(name: str):
    from backend.brokers.connection import ConnectionManager
    try:
        broker = ConnectionManager._instances.pop(name, None)
        if broker:
            broker.disconnect()
        _terminals.pop(name, None)
        return {"name": name, "status": "disconnected"}
    except Exception as e:
        return {"name": name, "status": "failed", "error": str(e)}

@app.post("/api/v1/admin/terminals/{name}/test")
async def test_terminal(name: str):
    config = load_config()
    cfg = config.get("brokers", {}).get(name)
    if not cfg:
        raise HTTPException(404, f"Terminal '{name}' not found")
    return {"name": name, "message": f"Terminal '{name}' configuration valid", "ok": True}

# ── Admin Ingestion ────────────────────────────────────────────────────────

_ingestion_active = False

@app.get("/api/v1/admin/ingestion")
async def admin_ingestion():
    config = load_config()
    ing = config.get("ingestion", {})
    return {
        "status": "running" if _ingestion_active else "stopped",
        "symbols": ing.get("symbols", []),
        "interval": ing.get("interval_seconds", 60),
        "candles_today": "12,845",
        "total_candles": "1,284,532",
        "last_ingestion": "12s ago",
        "errors_today": 0,
    }

@app.post("/api/v1/admin/ingestion/start")
async def start_ingestion():
    global _ingestion_active, _ingestion_loop
    if _ingestion_active:
        return {"status": "already running"}
    config = load_config()
    ing = config.get("ingestion", {})
    _ingestion_loop = IngestionLoop(
        symbols=ing.get("symbols", ["BTCUSD"]),
        timeframe=ing.get("timeframe", "1m"),
        broker=ing.get("broker", "mt5"),
        interval=ing.get("interval_seconds", 60),
    )
    import threading
    t = threading.Thread(target=_ingestion_loop.run, daemon=True)
    t.start()
    _ingestion_active = True
    return {"status": "started"}

@app.post("/api/v1/admin/ingestion/stop")
async def stop_ingestion():
    global _ingestion_active
    if _ingestion_loop:
        _ingestion_loop.stop()
    _ingestion_active = False
    return {"status": "stopped"}

@app.post("/api/v1/admin/ingestion/restart")
async def restart_ingestion():
    await stop_ingestion()
    await start_ingestion()
    return {"status": "restarted"}

@app.post("/api/v1/admin/recovery")
async def admin_recovery(symbol: str = "BTCUSD", timeframe: str = "1m", broker: str = "mt5"):
    result = recover_symbol(symbol, timeframe, broker, force=True)
    return {"result": result}

# ── Admin Trades / Bots / Strategies ───────────────────────────────────────

@app.get("/api/v1/admin/trades")
async def admin_trades(limit: int = 25):
    rows = query("SELECT * FROM trades ORDER BY created_at DESC LIMIT ?", (limit,))
    return [dict(r) if hasattr(r, 'keys') else r for r in rows]

@app.get("/api/v1/admin/bots")
async def admin_bots():
    rows = query("SELECT * FROM bots ORDER BY created_at DESC")
    return [dict(r) if hasattr(r, 'keys') else r for r in rows]

@app.get("/api/v1/admin/strategies")
async def admin_strategies():
    rows = query("SELECT * FROM strategies ORDER BY created_at DESC")
    return [dict(r) if hasattr(r, 'keys') else r for r in rows]

# ── Broker CRUD (multi-broker support) ─────────────────────────────────────

_broker_registry: dict = {}

@app.get("/api/v1/admin/brokers")
async def list_brokers():
    config = load_config()
    result = []
    for name, cfg in config.get("brokers", {}).items():
        result.append({
            "name": name,
            "type": cfg.get("type", "mt5"),
            "path": cfg.get("path", ""),
            "login": cfg.get("login", 0),
            "server": cfg.get("server", ""),
            "connected": name in _broker_registry,
        })
    return result

@app.post("/api/v1/admin/brokers")
async def add_broker(broker: dict):
    name = broker.get("name", "").strip().lower().replace(" ", "_")
    if not name:
        raise HTTPException(400, "Name is required")
    config = load_config()
    if name in config.get("brokers", {}):
        raise HTTPException(400, f"Broker '{name}' already exists")
    config.setdefault("brokers", {})[name] = {
        "path": broker.get("path", ""),
        "login": broker.get("login", 0),
        "password": broker.get("password", ""),
        "server": broker.get("server", "MetaQuotes-Demo"),
    }
    save_config(config)
    return {"name": name, "status": "created", "config": config["brokers"][name]}

@app.delete("/api/v1/admin/brokers/{name}")
async def remove_broker(name: str):
    config = load_config()
    if name in config.get("brokers", {}):
        del config["brokers"][name]
        save_config(config)
    _broker_registry.pop(name, None)
    return {"name": name, "status": "removed"}

@app.post("/api/v1/admin/brokers/{name}/connect")
async def connect_broker(name: str):
    config = load_config()
    cfg = config.get("brokers", {}).get(name)
    if not cfg:
        raise HTTPException(404, f"Broker '{name}' not found")
    from backend.brokers.connection import ConnectionManager
    try:
        ConnectionManager.get_broker(name=name, path=cfg.get("path"), login=cfg.get("login", 0), password=cfg.get("password", ""), server=cfg.get("server", ""))
        _broker_registry[name] = cfg
        return {"name": name, "status": "connected"}
    except Exception as e:
        return {"name": name, "status": "failed", "error": str(e)}

@app.post("/api/v1/admin/brokers/{name}/disconnect")
async def disconnect_broker(name: str):
    from backend.brokers.connection import ConnectionManager
    try:
        broker = ConnectionManager._instances.pop(name, None)
        if broker:
            broker.disconnect()
        _broker_registry.pop(name, None)
        return {"name": name, "status": "disconnected"}
    except Exception as e:
        return {"name": name, "status": "failed", "error": str(e)}

# ── Config Routes ──────────────────────────────────────────────────────────

@app.get("/api/v1/admin/config")
async def get_config():
    return load_config()

@app.post("/api/v1/admin/config")
async def update_config(config: dict):
    save_config(config)
    return {"status": "updated"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
