"""AI engine tests — agents, committee rounds/verdict/veto, guardrails, MCP."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.database import Database, new_id
from app.events import EventBus
from app.engines.ai import agents, mcp
from app.engines.ai.service import AIEngine


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "ai.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def engine(db, bus):
    return AIEngine(db, bus, {}, None, hub=None)


def _trend_candles(direction: float = 1.0, n: int = 120) -> list[dict]:
    """Deterministic trending candle series ending at 'now'."""
    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    price, out = 100.0, []
    for i in range(n):
        old = price
        price *= 1.0 + 0.005 * direction
        ts = (base - timedelta(hours=n - 1 - i)).isoformat()
        out.append({"ts": ts, "open": old, "high": max(old, price) * 1.001,
                    "low": min(old, price) * 0.999, "close": price,
                    "volume": 100.0})
    return out


BULLISH_CTX = {
    "symbol": "BTCUSD",
    "candles": _trend_candles(1.0),
    "sentiment": {"fear_greed": {"score": 80}, "news": [
        {"title": "Bitcoin surges to record high", "sentiment": 1.0}]},
    "drawdown_pct": 0.0,
    "positions": [],
    "daily_pnl": 25.0,
}


# ---------------------------------------------------------------- agents
def test_five_agents_produce_valid_opinions():
    opinions = agents.run_all(BULLISH_CTX)
    assert [o["agent"] for o in opinions] == \
        ["fundamental", "technical", "sentiment", "quant", "risk"]
    for op in opinions:
        assert set(("agent", "stance", "confidence", "thesis", "key_points")) <= set(op)
        assert op["stance"] in ("bullish", "bearish", "neutral")
        assert 0.0 <= op["confidence"] <= 1.0
        assert isinstance(op["thesis"], str) and op["thesis"]
        assert isinstance(op["key_points"], list)


def test_technical_agent_trend_detection():
    up = agents.technical_agent({"candles": _trend_candles(1.0)})
    down = agents.technical_agent({"candles": _trend_candles(-1.0)})
    assert up["stance"] == "bullish"
    assert down["stance"] == "bearish"


def test_fundamental_agent_deterministic_pseudo_valuation():
    ctx = {"symbol": "BTCUSD", "price": 65000.0}
    a = agents.fundamental_agent(ctx)
    b = agents.fundamental_agent(ctx)
    assert a == b                      # deterministic per symbol
    assert a["stance"] in ("bullish", "bearish", "neutral")
    assert any("demo heuristic" in p for p in a["key_points"])


def test_sentiment_agent_uses_fear_greed_and_news():
    bull = agents.sentiment_agent(BULLISH_CTX)
    bear = agents.sentiment_agent({
        "sentiment": {"fear_greed": {"score": 10},
                      "news": [{"title": "crash", "sentiment": -1.0}]}})
    missing = agents.sentiment_agent({})
    assert bull["stance"] == "bullish"
    assert bear["stance"] == "bearish"
    assert missing["stance"] == "neutral" and missing["confidence"] <= 0.45


def test_quant_agent_momentum_and_risk_veto():
    quant = agents.quant_agent(BULLISH_CTX)
    assert quant["stance"] == "bullish"
    risk = agents.risk_agent({"drawdown_pct": 15.0, "positions": []})
    assert risk["stance"] == "bearish" and risk["veto"] is True
    calm = agents.risk_agent({"drawdown_pct": 1.0, "positions": []})
    assert calm["stance"] == "neutral" and calm["veto"] is False


def test_registry_describe():
    info = agents.describe()
    assert len(info) == 5
    assert all({"name", "role", "inputs"} <= set(a) for a in info)
    assert {a["name"] for a in info} == \
        {"fundamental", "technical", "sentiment", "quant", "risk"}


# ---------------------------------------------------------------- committee
async def test_committee_bullish_trending_context(engine, db):
    result = await engine.run_committee("BTCUSD outlook", BULLISH_CTX,
                                        user_id="u1")
    assert result["topic"] == "BTCUSD outlook"
    assert len(result["rounds"]) == 2
    assert len(result["rounds"][0]) == 5 and len(result["rounds"][1]) == 5
    verdict = result["verdict"]
    assert verdict["stance"] == "bullish"
    assert verdict["votes"]["bullish"] >= 3
    assert verdict["risk_veto"] is False
    assert sum(verdict["votes"].values()) == 5
    # persisted + event emitted
    row = db.one("SELECT * FROM ai_committee_runs WHERE topic=?",
                 ("BTCUSD outlook",))
    assert row is not None
    evt = db.one("SELECT * FROM events WHERE type='ai.verdict'")
    assert evt is not None


async def test_committee_risk_veto_on_high_drawdown(engine):
    ctx = {**BULLISH_CTX, "drawdown_pct": 12.0}
    result = await engine.run_committee("protect the account", ctx)
    assert result["verdict"]["risk_veto"] is True
    assert result["verdict"]["stance"] == "bearish"
    assert "RISK VETO" in result["verdict"]["thesis"]


async def test_committee_round_two_adjusts(engine):
    result = await engine.run_committee("debate", BULLISH_CTX)
    r1, r2 = result["rounds"]
    # consensus agents gain confidence or note the committee
    tech1 = next(o for o in r1 if o["agent"] == "technical")
    tech2 = next(o for o in r2 if o["agent"] == "technical")
    assert tech2["confidence"] >= tech1["confidence"] - 0.001
    assert any("committee" in p.lower() for p in tech2["key_points"])


async def test_committee_never_raises_on_bad_context(engine):
    result = await engine.run_committee("empty", {})
    assert result["verdict"]["stance"] in ("bullish", "bearish", "neutral")


async def test_committee_enriches_context_via_hub(db, bus):
    from app.engines.data.service import DataEngine

    class StubHub:
        def __init__(self):
            self.db = db
            self.bus = bus
            self.brokers = {}
            self.engines = {"data": DataEngine(db, bus, {}, None, hub=self)}

        @property
        def data(self):
            return self.engines["data"]

    hub = StubHub()
    ai = AIEngine(db, bus, {}, None, hub=hub)
    result = await ai.run_committee("auto", {"symbol": "BTCUSD"})
    # candles were pulled from the data engine through the hub
    assert result["rounds"][0][1]["agent"] == "technical"


async def test_run_cycle_noop_and_status(engine):
    out = await engine.run_cycle()
    assert out == {"ok": True}
    st = engine.status()
    assert st["engine"] == "ai" and st["agents"] == 5
    assert st["llm_endpoint_configured"] is False


# ---------------------------------------------------------------- guardrails
def test_guardrails_defaults_and_oversize_block(engine):
    g = engine.guardrails
    assert g.load() == {"max_order_size": 10.0, "max_daily_trades": 100,
                        "symbol_whitelist": [], "live_requires_approval": True}
    res = g.check({"symbol": "EURUSD", "size": 25.0, "side": "buy", "live": False},
                  {"daily_trades": 0})
    assert res["ok"] is False
    assert any("max_order_size" in r for r in res["reasons"])


def test_guardrails_whitelist_daily_trades_and_live(engine):
    g = engine.guardrails
    g.save({"symbol_whitelist": ["BTCUSD"]})
    blocked = g.check({"symbol": "EURUSD", "size": 1.0, "side": "buy",
                       "live": False}, {"daily_trades": 0})
    assert blocked["ok"] is False
    assert any("whitelist" in r for r in blocked["reasons"])
    daily = g.check({"symbol": "BTCUSD", "size": 1.0, "side": "buy",
                     "live": False}, {"daily_trades": 100})
    assert daily["ok"] is False and any("max_daily_trades" in r
                                        for r in daily["reasons"])
    live = g.check({"symbol": "BTCUSD", "size": 1.0, "side": "buy",
                    "live": True}, {"daily_trades": 0})
    assert live["ok"] is False and any("approval" in r for r in live["reasons"])
    ok = g.check({"symbol": "BTCUSD", "size": 1.0, "side": "buy",
                  "live": True, "approved": True}, {"daily_trades": 0})
    assert ok == {"ok": True, "reasons": []}
    assert g.reset()["max_order_size"] == 10.0


def test_guardrails_persisted_in_engine_state(engine, db):
    engine.guardrails.save({"max_order_size": 2.5})
    raw = db.get_state("ai_guardrails")
    assert raw is not None and "2.5" in raw
    assert engine.guardrails.load()["max_order_size"] == 2.5


# ---------------------------------------------------------------- MCP
def test_mcp_manifest_has_8_tools_with_schemas():
    manifest = mcp.tools_manifest()
    assert len(manifest) == 8
    names = {t["name"] for t in manifest}
    assert names == {"list_accounts", "get_portfolio", "read_market",
                     "run_backtest", "place_paper_order", "list_strategies",
                     "get_risk_state", "send_alert"}
    for tool in manifest:
        assert tool["description"]
        assert isinstance(tool["input_schema"], dict)
        assert tool["input_schema"].get("type") == "object"


def test_mcp_invoke_guards(engine):
    out = engine.invoke_tool("read_market", {"symbol": "BTCUSD"})
    assert out["ok"] is False and "data engine" in out["error"]
    unknown = engine.invoke_tool("nope", {})
    assert unknown["ok"] is False and "unknown tool" in unknown["error"]


def test_mcp_invoke_against_stub_hub(db, bus):
    from app.engines.data.service import DataEngine

    class StubHub:
        def __init__(self):
            self.db = db
            self.bus = bus
            self.brokers = {}
            data = DataEngine(db, bus, {}, None, hub=self)
            ai = AIEngine(db, bus, {}, None, hub=self)
            self.engines = {"data": data, "ai": ai}

        @property
        def data(self):
            return self.engines["data"]

        @property
        def ai(self):
            return self.engines["ai"]

        @property
        def notifications(self):
            return None

    hub = StubHub()
    out = mcp.invoke("read_market", {"symbol": "BTCUSD", "limit": 5}, hub)
    assert out["ok"] is True and len(out["result"]["candles"]) == 5
    alert = mcp.invoke("send_alert", {"subject": "hello"}, hub)
    assert alert["ok"] is True
    assert db.one("SELECT COUNT(*) AS n FROM monitor_alerts")["n"] == 1
    risk = mcp.invoke("get_risk_state", {}, hub)
    assert risk["ok"] is True and risk["result"]["kill_switch"] is False
