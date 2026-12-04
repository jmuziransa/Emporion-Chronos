"""Strategy Lab unit tests — indicators, rule DSL, sandbox, webhooks,
SRP runners, importers and the LabEngine itself (temp DB, no app fixture)."""
from __future__ import annotations

import asyncio

import numpy as np
import pandas as pd
import pytest

from app.engines.lab import builder, sandbox, webhooks
from app.engines.lab.importers import import_ea, import_pine
from app.engines.lab.runtime import evaluate_runner
from app.engines.lab.service import LabEngine
from app.database import Database
from app.events import EventBus


# ------------------------------------------------------------------ helpers
def make_df(n: int = 200, drift: float = 0.0, seed: int = 7) -> pd.DataFrame:
    rng = np.random.RandomState(seed)
    close = 100.0 * np.cumprod(1.0 + drift + rng.normal(0, 0.01, n))
    ts = pd.date_range("2024-01-01", periods=n, freq="1h")
    return pd.DataFrame({
        "ts": ts.astype(str),
        "open": np.concatenate(([100.0], close[:-1])),
        "high": close * 1.004, "low": close * 0.996, "close": close,
        "volume": np.full(n, 1000.0),
    })


def make_engine(tmp_path, brokers=None, execution=None, hub=None) -> LabEngine:
    db = Database(str(tmp_path / "lab.db"))
    bus = EventBus(db)
    return LabEngine(db, bus, brokers or {}, None, execution=execution, hub=hub)


# ------------------------------------------------------------------ indicators
def test_sma_matches_manual_mean():
    df = make_df(50)
    out = builder.sma(df["close"], 10)
    assert out.iloc[9] == pytest.approx(df["close"][:10].mean(), rel=1e-9)


def test_ema_follows_recursion():
    values = [10.0, 11.0, 12.0, 13.0, 14.0]
    alpha = 2.0 / (3 + 1)
    expected = values[0]
    for v in values[1:]:
        expected = alpha * v + (1 - alpha) * expected
    assert builder.ema(values, 3).iloc[-1] == pytest.approx(expected, rel=1e-9)


def test_rsi_bounded_0_100():
    df = make_df(300, drift=0.001)
    rsi = builder.rsi(df["close"], 14)
    assert (rsi >= 0.0).all() and (rsi <= 100.0).all()


def test_rsi_pure_uptrend_is_100():
    rising = pd.Series(np.linspace(100, 200, 60))
    rsi = builder.rsi(rising, 14)
    assert rsi.iloc[-1] == pytest.approx(100.0)


def test_bbands_ordering():
    df = make_df(120)
    bands = builder.bbands(df["close"], 20)
    assert (bands["bbands_upper"] >= bands["bbands_mid"]).all()
    assert (bands["bbands_mid"] >= bands["bbands_lower"]).all()


def test_atr_and_stoch_sane():
    df = make_df(120)
    assert (builder.atr(df, 14).iloc[5:] > 0).all()
    stoch = builder.stoch(df, 14)
    assert (stoch["stoch_k"] >= 0).all() and (stoch["stoch_k"] <= 100).all()


def test_momentum_is_difference():
    df = make_df(30)
    mom = builder.momentum(df["close"], 5)
    assert mom.iloc[10] == pytest.approx(df["close"].iloc[10] - df["close"].iloc[5])


# ------------------------------------------------------------------ rule DSL
def test_dsl_buy_when_rsi_oversold():
    df = make_df(200, drift=-0.002, seed=3)      # falling market -> low RSI
    config = {"rules": [{"if": {"left": "rsi_14", "op": "<", "right": 30},
                         "then": {"action": "buy", "size_pct": 2.5}}]}
    intents = builder.evaluate(config, df)
    assert intents and all(i["action"] == "buy" for i in intents)
    assert intents[0]["size_pct"] == 2.5
    assert intents[0]["bar_ts"] == str(df["ts"].iloc[intents[0]["bar_index"]])


def test_dsl_exit_rules_close():
    df = make_df(200, drift=0.002)
    config = {"exit_rules": [{"if": {"left": "rsi_14", "op": ">", "right": 70},
                              "then": {"action": "close"}}]}
    intents = builder.evaluate(config, df)
    assert intents and all(i["action"] == "close" for i in intents)


def test_dsl_cross_above_and_below():
    df = make_df(300, drift=0.001, seed=11)
    cross = {"rules": [{"if": {"left": "sma_5", "op": "cross_above", "right": "sma_30"},
                        "then": {"action": "buy", "size_pct": 1}},
                       {"if": {"left": "sma_5", "op": "cross_below", "right": "sma_30"},
                        "then": {"action": "close"}}]}
    intents = builder.evaluate(cross, df)
    actions = [i["action"] for i in intents]
    assert "buy" in actions or "close" in actions
    # crosses must be sparse: at most a handful of crossings in 300 bars
    assert len(intents) < 30


def test_dsl_numeric_and_column_operands():
    df = make_df(100)
    config = {"rules": [{"if": {"left": "close", "op": ">", "right": 101.0},
                         "then": {"action": "sell", "size_pct": 1}}]}
    intents = builder.evaluate(config, df)
    assert all(df["close"].iloc[i["bar_index"]] > 101.0 for i in intents)


def test_dsl_unknown_operand_ignored():
    df = make_df(50)
    config = {"rules": [{"if": {"left": "nope_42", "op": "<", "right": 1},
                         "then": {"action": "buy"}}]}
    assert builder.evaluate(config, df) == []


def test_evaluate_latest_only_last_bar():
    df = make_df(120)
    config = {"rules": [{"if": {"left": "close", "op": ">", "right": 0},
                         "then": {"action": "buy"}}]}
    latest = builder.evaluate_latest(config, df)
    assert len(latest) == 1
    assert latest[0]["bar_index"] == len(df) - 1


# ------------------------------------------------------------------ sandbox
def test_sandbox_runs_strategy_function():
    df = make_df(120, drift=-0.002, seed=3)
    code = """
def strategy(ctx):
    rsi = ctx.indicators("rsi_14")
    if rsi and rsi[-1] is not None and rsi[-1] < 45:
        ctx.buy(3)
        print("oversold", rsi[-1])
"""
    out = sandbox.run_code_strategy(code, df, capital=100_000)
    assert out["ok"] is True
    assert any(i["action"] == "buy" and i["size_pct"] == 3 for i in out["intents"])
    assert any("oversold" in line for line in out["logs"])


def test_sandbox_top_level_ctx_style():
    df = make_df(60)
    out = sandbox.run_code_strategy("ctx.buy(1)\nctx.close()\n", df)
    assert out["ok"] is True
    assert [i["action"] for i in out["intents"]] == ["buy", "close"]


@pytest.mark.parametrize("evil", [
    "import os\n",
    "x = eval('1+1')\n",
    "f = open('/etc/passwd')\n",
    "exec('import sys')\n",
])
def test_sandbox_blocks_dangerous_builtins(evil):
    df = make_df(30)
    out = sandbox.run_code_strategy(evil, df)
    assert out["ok"] is False
    assert out["error"]


def test_sandbox_step_budget_blocks_huge_loops():
    df = make_df(20)
    out = sandbox.run_code_strategy(
        "total = 0\nfor i in range(999999999):\n    total = total + 1\n", df)
    assert out["ok"] is False
    assert "SandboxError" in out["error"]


def test_sandbox_syntax_error_is_structured():
    df = make_df(10)
    out = sandbox.run_code_strategy("def broken(:\n", df)
    assert out["ok"] is False and "error" in out


def test_sandbox_indicators_lookup():
    df = make_df(60)
    out = sandbox.run_code_strategy(
        'def strategy(ctx):\n    sma = ctx.indicators("sma", 5)\n'
        '    if sma and sma[-1]:\n        ctx.buy(1)\n', df)
    assert out["ok"] is True


# ------------------------------------------------------------------ webhooks
def test_webhook_ingest_generic_payload():
    sig = webhooks.ingest({"secret": "abc", "symbol": "btcusd", "side": "buy",
                           "price": "67000", "size": "0.5", "type": "market"})
    assert sig["source"] == "webhook" and sig["side"] == "buy"
    assert sig["symbol"] == "BTCUSD" and sig["price"] == 67000.0 and sig["size"] == 0.5


def test_webhook_ingest_tradingview():
    sig = webhooks.ingest({"passphrase": "pw", "action": "long",
                           "ticker": "BINANCE:BTCUSDT", "price": "67000"})
    assert sig["source"] == "tv" and sig["side"] == "buy"
    assert sig["symbol"] == "BTCUSD"           # USDT suffix normalised


def test_webhook_ingest_rejects_garbage():
    with pytest.raises(webhooks.WebhookError):
        webhooks.ingest({"foo": "bar"})
    with pytest.raises(webhooks.WebhookError):
        webhooks.ingest("not-a-dict")


def test_webhook_secret_hashing():
    h = webhooks.hash_secret("s3cret")
    assert h == webhooks.hash_secret("s3cret")
    assert webhooks.verify_secret("s3cret", h)
    assert not webhooks.verify_secret("wrong", h)


# ------------------------------------------------------------------ SRP runner
async def test_runner_error_path():
    res = await evaluate_runner("http://127.0.0.1:1", candles=[{"ts": "x", "close": 1}])
    assert res["ok"] is False
    assert res["status"] == "runner_error"
    assert res["error"]


# ------------------------------------------------------------------ importers
EA_TEXT = """
//+------------------------------------------------------------------+
extern double Lots        = 0.10;
extern int    StopLoss    = 50;   // pips
extern int    TakeProfit  = 100;
extern string TradeSymbol = "EURUSD";
int start() {
  if (Symbol() == "EURUSD" && iRSI(NULL, 0, 14, PRICE_CLOSE, 1) < 30)
     OrderSend(TradeSymbol, OP_BUY, Lots, Ask, 3, Ask-StopLoss*Point, Ask+TakeProfit*Point);
  double ma = iMA(NULL, 0, 50, 0, MODE_SMA, PRICE_CLOSE);
}
"""

PINE_TEXT = """
//@version=5
strategy("RSI Bot", overlay=true, default_qty=1)
symbol = "BINANCE:BTCUSDT"
r = ta.rsi(close, 14)
s = ta.sma(close, 50)
strategy.entry("Long", strategy.long)
"""


def test_import_ea_extracts_symbol_lot_sl():
    out = import_ea(EA_TEXT)
    assert out["ok"] and out["needs_review"]
    assert out["config"]["symbol"] == "EURUSD"
    assert out["config"]["risk"]["lot"] == pytest.approx(0.10)
    assert out["config"]["risk"]["sl_pips"] == 50
    findings = " ".join(out["findings"]).lower()
    assert "eurusd" in findings and "0.1" in findings


def test_import_ea_indicator_hints():
    out = import_ea(EA_TEXT)
    tokens = [r["if"]["left"] for r in out["config"]["rules"]]
    assert any(t.startswith("rsi") for t in tokens)
    assert " ".join(out["findings"]).lower().count("rsi") >= 1
    assert any(t.startswith("sma") for t in tokens) or "ma ->" in " ".join(out["findings"])


def test_import_pine_extracts_indicators():
    out = import_pine(PINE_TEXT)
    assert out["ok"] and out["needs_review"]
    assert out["config"]["symbol"] == "BTCUSD"
    assert " ".join(out["findings"]).lower().count("rsi")


def test_import_empty_source_fails_cleanly():
    assert import_ea("   ")["ok"] is False
    assert import_pine("")["ok"] is False


# ------------------------------------------------------------------ LabEngine
def test_lab_engine_crud(tmp_path):
    lab = make_engine(tmp_path)
    created = lab.create_strategy("u1", "My Strat", kind="builder",
                                  config={"rules": []}, symbol="BTCUSD")
    sid = created["id"]
    assert created["kind"] == "builder" and created["status"] == "draft"
    assert lab.get_strategy(sid)["name"] == "My Strat"
    assert len(lab.list_strategies("u1")) == 1
    lab.update_strategy(sid, {"name": "Renamed"})
    assert lab.get_strategy(sid)["name"] == "Renamed"
    assert lab.delete_strategy(sid) and lab.get_strategy(sid) is None
    with pytest.raises(ValueError):
        lab.create_strategy("u1", "Bad", kind="nonsense")


def test_lab_engine_activate_creates_paper_account(tmp_path):
    from app.brokers.paper import PaperBroker
    lab = make_engine(tmp_path, brokers={"paper": PaperBroker()})
    sid = lab.create_strategy("u1", "Paper", kind="builder", symbol="EURUSD")["id"]
    active = asyncio.run(lab.activate(sid))
    assert active["status"] == "active"
    assert active["paper_account_id"]
    row = lab.db.one("SELECT * FROM broker_accounts WHERE id=?", (active["paper_account_id"],))
    assert row["platform"] == "paper"
    # second strategy reuses the same paper account
    sid2 = lab.create_strategy("u1", "Two", kind="builder")["id"]
    active2 = asyncio.run(lab.activate(sid2))
    assert active2["paper_account_id"] == active["paper_account_id"]


def test_lab_engine_webhook_wrong_secret(tmp_path):
    lab = make_engine(tmp_path)
    lab.create_strategy("u1", "Hook", kind="webhook",
                        config={"secret": "s3cret", "symbol_default": "EURUSD"})
    res = asyncio.run(lab.ingest_webhook({"secret": "wrong", "side": "buy"}))
    assert res["ok"] is False and "secret" in res["error"]


def test_lab_engine_webhook_records_signal_no_execution(tmp_path):
    lab = make_engine(tmp_path)      # execution=None -> no_execution
    lab.create_strategy("u1", "Hook", kind="webhook",
                        config={"secret": "s3cret", "symbol_default": "XAUUSD"})
    res = asyncio.run(lab.ingest_webhook({"secret": "s3cret", "side": "buy",
                                          "price": 2400, "size": 0.5}))
    assert res["ok"] is True and res["status"] == "no_execution"
    signals = lab.list_signals("u1")
    assert len(signals) == 1
    assert signals[0]["symbol"] == "XAUUSD" and signals[0]["side"] == "buy"
    assert signals[0]["status"] == "no_execution"


async def test_lab_engine_cycle_builder_strategy(tmp_path):
    lab = make_engine(tmp_path)      # hub=None -> synthetic candle fallback
    lab.create_strategy("u1", "AlwaysBuy", kind="builder",
                        config={"rules": [{"if": {"left": "close", "op": ">", "right": 0},
                                           "then": {"action": "buy", "size_pct": 2}}]},
                        symbol="BTCUSD", timeframe="1h")
    sid = lab.db.one("SELECT id FROM lab_strategies")["id"]
    await lab.activate(sid)
    out = await lab.run_cycle()
    assert out["strategies"] == 1 and out["signals"] >= 1
    assert lab.list_signals("u1")[0]["source"] == "builder"
    # dedup: the same bar must not re-signal on the next cycle
    out2 = await lab.run_cycle()
    assert out2["signals"] == 0


def test_lab_engine_status_and_runner_crud(tmp_path):
    lab = make_engine(tmp_path)
    runner = lab.register_runner("u1", "RustBot", "http://localhost:9000")
    assert lab.list_runners("u1")[0]["name"] == "RustBot"
    assert lab.delete_runner(runner["id"])
    st = lab.status()
    assert st["name"] == "lab" and "active_strategies" in st
