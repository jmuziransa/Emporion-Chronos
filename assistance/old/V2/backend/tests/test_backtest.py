"""Backtest engine unit tests — metrics math, event-driven simulation,
vectorized sweeps, robustness and the BacktestEngine itself."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.engines.backtest import eventdrive, metrics, robustness, vectorized
from app.engines.backtest.service import BacktestEngine, synthetic_candles
from app.database import Database
from app.events import EventBus

PPY = 365


# ------------------------------------------------------------------ helpers
def trending_df(n: int = 300, drift: float = 0.004, vol: float = 0.004,
                seed: int = 7) -> pd.DataFrame:
    """A steadily rising market — a long/flat MA cross must be profitable."""
    rng = np.random.RandomState(seed)
    close = 100.0 * np.cumprod(1.0 + drift + rng.normal(0, vol, n))
    ts = pd.date_range("2024-01-01", periods=n, freq="1h")
    return pd.DataFrame({
        "ts": ts.astype(str),
        "open": np.concatenate(([100.0], close[:-1])),
        "high": close * (1 + vol / 2), "low": close * (1 - vol / 2), "close": close,
        "volume": np.full(n, 1000.0),
    })


def make_engine(tmp_path) -> BacktestEngine:
    db = Database(str(tmp_path / "bt.db"))
    bus = EventBus(db)
    return BacktestEngine(db, bus, {}, None, None)


# ------------------------------------------------------------------ metrics
def test_metrics_total_return_and_max_drawdown():
    equity = [100.0, 120.0, 90.0, 110.0]
    m = metrics.compute_metrics(equity, [], PPY)
    assert m["total_return_pct"] == pytest.approx(10.0, rel=1e-6)
    assert m["max_drawdown_pct"] == pytest.approx(25.0, rel=1e-6)   # (120-90)/120


def test_metrics_sharpe_known_value():
    # equity growing by alternating +2% / +1% returns -> known mean/std
    returns = [0.02, 0.01] * 50
    equity = [100.0]
    for r in returns:
        equity.append(equity[-1] * (1 + r))
    expected = np.mean(returns) / np.std(returns) * math.sqrt(PPY)
    m = metrics.compute_metrics(equity, [], PPY)
    assert m["sharpe"] == pytest.approx(expected, rel=1e-4)


def test_metrics_sortino_positive_and_defined():
    returns = [0.02, -0.01, 0.03, -0.005, 0.015, 0.01] * 20
    equity = [100.0]
    for r in returns:
        equity.append(equity[-1] * (1 + r))
    # downside deviation uses ALL bars (zeros for winners) — see metrics docstring
    downside_dev = np.sqrt(np.mean(np.square(np.minimum(returns, 0.0))))
    expected = np.mean(returns) / downside_dev * math.sqrt(PPY)
    m = metrics.compute_metrics(equity, [], PPY)
    assert m["sortino"] == pytest.approx(expected, rel=1e-3)
    assert m["sortino"] > m["sharpe"]


def test_metrics_cagr():
    # one year of daily bars doubling the account -> ~100% CAGR
    equity = list(np.linspace(100.0, 200.0, PPY + 1))
    m = metrics.compute_metrics(equity, [], PPY)
    assert m["cagr"] == pytest.approx(100.0, rel=2e-3)


def test_metrics_trades_block():
    trades = [
        {"pnl": 100.0, "pnl_pct": 10.0, "bars_held": 5},
        {"pnl": -50.0, "pnl_pct": -5.0, "bars_held": 3},
        {"pnl": 25.0, "pnl_pct": 2.5, "bars_held": 2},
    ]
    m = metrics.compute_metrics([100.0, 110.0], trades, PPY)
    assert m["trades_count"] == 3
    assert m["win_rate"] == pytest.approx(200.0 / 3, rel=1e-6)
    assert m["profit_factor"] == pytest.approx(125.0 / 50.0, rel=1e-6)
    assert m["expectancy"] == pytest.approx(75.0 / 3, rel=1e-6)
    assert m["best_trade_pct"] == 10.0 and m["worst_trade_pct"] == -5.0
    assert m["avg_trade_pct"] == pytest.approx(7.5 / 3, rel=1e-6)
    assert m["exposure_pct"] == pytest.approx(100.0)   # 10 of 1 bar capped


def test_metrics_calmar_and_recovery():
    equity = [100.0, 150.0, 100.0, 200.0]     # dd = 33.33%, ret = +100%
    m = metrics.compute_metrics(equity, [], PPY)
    assert m["recovery_factor"] == pytest.approx(100.0 / 33.3333, rel=1e-3)
    assert m["calmar"] > 0


def test_metrics_degenerate_equity():
    m = metrics.compute_metrics([100.0], [])
    assert m["sharpe"] == 0.0 and m["trades_count"] == 0
    m2 = metrics.compute_metrics([], [])
    assert m2["total_return_pct"] == 0.0


def test_periods_per_year_mapping():
    assert metrics.periods_per_year("1h") == 8760
    assert metrics.periods_per_year("1d") == 365
    assert metrics.periods_per_year("1m") == 525600
    assert metrics.periods_per_year("bogus") == 8760


# ------------------------------------------------------------------ eventdrive
CROSS_CFG = {
    "rules": [{"if": {"left": "sma_5", "op": "cross_above", "right": "sma_30"},
               "then": {"action": "buy", "size_pct": 100}}],
    "exit_rules": [{"if": {"left": "sma_5", "op": "cross_below", "right": "sma_30"},
                    "then": {"action": "close"}}],
}


def test_eventdrive_profitable_cross_on_trend():
    df = trending_df(400, drift=0.005, vol=0.002)
    res = eventdrive.simulate(df, CROSS_CFG, {"capital": 100_000.0})
    assert res["metrics"]["trades_count"] >= 1
    assert res["metrics"]["total_return_pct"] > 0
    assert res["equity"][0] == 100_000.0
    assert res["equity"][-1] > 100_000.0
    assert all(t["side"] == "long" for t in res["trades"])


def test_eventdrive_partial_close_reduces_position():
    df = trending_df(60, drift=0.003)
    intents = [
        {"action": "buy", "size_pct": 100, "bar_index": 5},
        {"action": "close_partial", "fraction": 0.5, "bar_index": 15},
        {"action": "close", "bar_index": 40},
    ]
    res = eventdrive.simulate(df, intents, {"capital": 100_000.0})
    assert len(res["trades"]) == 2
    sizes = [t["size"] for t in res["trades"]]
    assert sizes[0] == pytest.approx(sizes[1], rel=1e-6)      # 50% + 50%
    assert sizes[0] < res["trades"][0]["size"] * 2            # each is a half
    assert res["trades"][0]["reason"] == "partial_close"


def test_eventdrive_slippage_worsens_fill():
    df = trending_df(60)
    intents = [{"action": "buy", "size_pct": 100, "bar_index": 5},
               {"action": "close", "bar_index": 40}]
    clean = eventdrive.simulate(df, intents, {"capital": 100_000.0, "slippage_bps": 0})
    slip = eventdrive.simulate(df, intents, {"capital": 100_000.0, "slippage_bps": 50})
    assert slip["trades"][0]["entry_price"] > clean["trades"][0]["entry_price"]
    assert slip["metrics"]["final_equity"] < clean["metrics"]["final_equity"]


def test_eventdrive_stop_loss_bracket():
    df = trending_df(120, drift=0.0, vol=0.02, seed=4)     # choppy, no drift
    intents = [{"action": "buy", "size_pct": 100, "bar_index": 3, "sl_pct": 1.0,
                "tp_pct": 20.0}]
    res = eventdrive.simulate(df, intents, {"capital": 100_000.0})
    assert len(res["trades"]) == 1
    trade = res["trades"][0]
    assert trade["reason"] == "stop_loss"
    assert trade["exit_price"] < trade["entry_price"]
    assert trade["pnl_pct"] == pytest.approx(-1.0, abs=0.15)


def test_eventdrive_limit_order_fills_on_dip():
    # mean-reverting series: price oscillates around 100
    n = 120
    close = 100.0 + 3.0 * np.sin(np.arange(n) / 6.0)
    df = pd.DataFrame({
        "ts": [str(i) for i in range(n)],
        "open": np.roll(close, 1), "high": close + 0.5, "low": close - 0.5,
        "close": close, "volume": np.full(n, 100.0)})
    df.loc[0, "open"] = 100.0
    limit = float(df["close"].iloc[0]) - 2.0            # below current price
    intents = [{"action": "buy", "size_pct": 100, "bar_index": 1,
                "order_type": "limit", "limit_price": limit},
               {"action": "close", "bar_index": n - 2}]
    res = eventdrive.simulate(df, intents, {"capital": 100_000.0})
    assert len(res["trades"]) == 1
    assert res["trades"][0]["entry_price"] <= limit + 1e-9


def test_eventdrive_latency_delays_fill():
    df = trending_df(60)
    intents = [{"action": "buy", "size_pct": 100, "bar_index": 5}]
    res = eventdrive.simulate(df, intents, {"capital": 100_000.0, "latency_bars": 2})
    assert res["trades"][0]["entry_ts"] == str(df["ts"].iloc[8])   # 5+1+2


def test_eventdrive_costs_reduce_equity():
    df = trending_df(80)
    intents = [{"action": "buy", "size_pct": 100, "bar_index": 2},
               {"action": "close", "bar_index": 60}]
    free = eventdrive.simulate(df, intents, {"capital": 100_000.0})
    costly = eventdrive.simulate(df, intents, {"capital": 100_000.0,
                                               "spread_bps": 5, "commission_bps": 3})
    assert costly["metrics"]["final_equity"] < free["metrics"]["final_equity"]


def test_eventdrive_reversal_closes_then_opens():
    df = trending_df(80)
    intents = [{"action": "buy", "size_pct": 50, "bar_index": 2},
               {"action": "sell", "size_pct": 50, "bar_index": 30}]
    res = eventdrive.simulate(df, intents, {"capital": 100_000.0})
    sides = [t["side"] for t in res["trades"]]
    assert "long" in sides and "short" in sides


def test_eventdrive_callable_strategy():
    df = trending_df(80)

    def strat(frame):
        return [{"action": "buy", "size_pct": 100, "bar_index": 3},
                {"action": "close", "bar_index": 50}]

    res = eventdrive.simulate(df, strat, {"capital": 100_000.0})
    assert res["metrics"]["trades_count"] == 1


# ------------------------------------------------------------------ vectorized
def test_vectorized_sweep_sorted_by_sharpe():
    df = trending_df(300)
    spec = {"kind": "cross", "fast": "sma", "slow": "sma"}
    results = vectorized.sweep(df, spec, {"fast": [5, 20], "slow": [30, 60]})
    assert len(results) == 4
    sharpes = [r["metrics"]["sharpe"] for r in results]
    assert sharpes == sorted(sharpes, reverse=True)
    assert all(r["metrics"]["trades_count"] >= 0 for r in results)


def test_vectorized_cross_beats_flat_on_trend():
    df = trending_df(300)
    spec = {"kind": "cross", "fast": "sma", "slow": "sma"}
    res = vectorized.run_one(df, spec, {"fast": 5, "slow": 30}, {"capital": 100_000.0})
    assert res["metrics"]["total_return_pct"] > 0
    assert res["metrics"]["trades_count"] >= 1
    assert res["equity"][0] == 100_000.0


def test_vectorized_builder_spec_param_substitution():
    df = trending_df(300)
    spec = {"kind": "builder", "config": {
        "rules": [{"if": {"left": "sma_{fast}", "op": "cross_above", "right": "sma_30"},
                   "then": {"action": "buy", "size_pct": 100}}],
        "exit_rules": [{"if": {"left": "sma_{fast}", "op": "cross_below", "right": "sma_30"},
                        "then": {"action": "close"}}]}}
    res = vectorized.run_one(df, spec, {"fast": 5}, {"capital": 100_000.0})
    assert res["metrics"]["trades_count"] >= 1
    fast_pos = vectorized.positions_from_spec(df, spec, {"fast": 5})
    assert set(np.unique(fast_pos.to_numpy())).issubset({0.0, 1.0})


# ------------------------------------------------------------------ robustness
def _sample_trades():
    rng = np.random.RandomState(9)
    return [{"pnl_pct": float(p), "pnl": float(p) * 10, "bars_held": 3}
            for p in rng.choice([1.5, -0.75, 2.2, -1.1, 0.9], size=40)]


def test_monte_carlo_deterministic_with_seed():
    trades = _sample_trades()
    a = robustness.monte_carlo(trades, n=300, seed=42)
    b = robustness.monte_carlo(trades, n=300, seed=42)
    assert a == b
    c = robustness.monte_carlo(trades, n=300, seed=7)
    assert c != a                      # different seed -> different draw


def test_monte_carlo_percentiles_ordered():
    out = robustness.monte_carlo(_sample_trades(), n=500, seed=1)
    assert out["p5"] <= out["p50"] <= out["p95"]
    assert out["max_dd_p5"] >= 0.0
    assert out["n_runs"] == 500


def test_walk_forward_segment_count():
    df = trending_df(200)
    spec = {"kind": "cross", "fast": "sma", "slow": "sma"}
    out = robustness.walk_forward(df, spec, segments=4)
    assert len(out["segments"]) == 4
    assert out["summary"]["segments"] == 4
    assert all(s["n_bars"] >= 40 for s in out["segments"])
    assert all("sharpe" in s["metrics"] for s in out["segments"])


def test_walk_forward_short_series_reports_error():
    out = robustness.walk_forward(trending_df(20), {"kind": "cross"}, segments=4)
    assert out["segments"] == [] and "error" in out


def test_out_of_sample_and_overfit_score():
    ins = {"sharpe": 2.0, "total_return_pct": 50.0, "max_drawdown_pct": 10.0,
           "win_rate": 60.0}
    oos = {"sharpe": 1.0, "total_return_pct": 20.0, "max_drawdown_pct": 12.0,
           "win_rate": 52.0}
    report = robustness.out_of_sample(ins, oos)
    assert report["in_sample"]["sharpe"] == 2.0
    assert report["degradation_pct"]["sharpe"] == pytest.approx(-50.0)
    assert robustness.overfit_score(2.0, 1.0) == pytest.approx(0.5)
    assert robustness.overfit_score(2.0, 2.5) == 0.0
    assert robustness.overfit_score(2.0, -1.0) == 1.0
    assert 0.0 <= report["overfit_score"] <= 1.0


# ------------------------------------------------------------------ engine
async def test_backtest_engine_end_to_end(tmp_path):
    bt = make_engine(tmp_path)          # hub=None -> synthetic candles
    bid = bt.create("u1", "cross run", "BTCUSD", "1h", strategy_ref={"kind": "builder",
                     "config": CROSS_CFG},
                    config={"engine": "event_driven", "capital": 100_000.0, "bars": 300})
    out = await bt.run(bid)
    assert out["status"] == "done"
    row = bt.get(bid)
    assert row["status"] == "done" and row["progress"] == 1.0
    assert len(row["equity_curve"]) >= 100
    assert row["metrics"]["trades_count"] >= 0
    assert "monte_carlo" in row["robustness"] and "walk_forward" in row["robustness"]
    events = bt.db.query("SELECT type, payload FROM events WHERE type='backtest.done'")
    assert events and bid in events[-1]["payload"]


async def test_backtest_engine_vectorized_run(tmp_path):
    bt = make_engine(tmp_path)
    bid = bt.create("u1", "sweep", "EURUSD", "1d",
                    strategy_ref={"kind": "cross", "fast": "sma", "slow": "sma"},
                    config={"engine": "vectorized", "bars": 250,
                            "param_grid": {"fast": [5, 10], "slow": [20, 50]}})
    out = await bt.run(bid)
    assert out["status"] == "done"
    robust = bt.get(bid)["robustness"]
    assert len(robust["grid_results"]) == 4
    assert robust["grid_results"][0]["metrics"]["sharpe"] >= \
        robust["grid_results"][-1]["metrics"]["sharpe"]


async def test_backtest_engine_failed_run_is_recorded(tmp_path):
    bt = make_engine(tmp_path)
    bid = bt.create("u1", "broken", "BTCUSD", "1h",
                    strategy_ref={"kind": "code", "code": "raise ValueError('boom')"},
                    config={"bars": 100})
    out = await bt.run(bid)
    assert "error" in out
    row = bt.get(bid)
    assert row["status"] == "failed" and "boom" in (row["log"] or "")


async def test_backtest_engine_run_cycle_one_per_tick(tmp_path):
    bt = make_engine(tmp_path)
    cfg = {"kind": "cross", "fast": "sma", "slow": "sma"}
    id1 = bt.create("u1", "a", "BTCUSD", "1h", strategy_ref=cfg, config={"bars": 120})
    id2 = bt.create("u1", "b", "BTCUSD", "1h", strategy_ref=cfg, config={"bars": 120})
    first = await bt.run_cycle()
    assert first and first.get("id") == id1
    assert bt.get(id1)["status"] == "done"
    assert bt.get(id2)["status"] == "queued"
    second = await bt.run_cycle()
    assert second and second.get("id") == id2
    empty = await bt.run_cycle()
    assert empty is None
    assert bt.status()["done"] == 2


def test_backtest_synthetic_candles_deterministic():
    a = synthetic_candles("BTCUSD", "1h", n=100, end=pd.Timestamp("2024-06-01", tz="UTC")
                          .to_pydatetime())
    b = synthetic_candles("BTCUSD", "1h", n=100, end=pd.Timestamp("2024-06-01", tz="UTC")
                          .to_pydatetime())
    assert a == b
    c = synthetic_candles("EURUSD", "1h", n=100, end=pd.Timestamp("2024-06-01", tz="UTC")
                          .to_pydatetime())
    assert a != c
    assert all(set(k for k in candle) == {"ts", "open", "high", "low", "close", "volume"}
               for candle in a)


def test_backtest_engine_list_delete(tmp_path):
    bt = make_engine(tmp_path)
    bid = bt.create("u1", "x", "BTCUSD", "1h")
    assert len(bt.list("u1")) == 1
    assert bt.list("u1")[0]["id"] == bid
    assert bt.delete(bid)
    assert bt.get(bid) is None
    st = bt.status()
    assert st["name"] == "backtest" and "queued" in st
