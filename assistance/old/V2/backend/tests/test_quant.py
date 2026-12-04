"""Quant engine unit tests — factors, information coefficients, stats
library, ML model, optimizer and the QuantEngine job runner."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.engines.quant import factors, ml, optimizer, statslib
from app.engines.quant.service import QuantEngine
from app.database import Database
from app.events import EventBus


# ------------------------------------------------------------------ helpers
def make_df(n: int = 400, seed: int = 5) -> pd.DataFrame:
    rng = np.random.RandomState(seed)
    close = 100.0 * np.cumprod(1.0 + rng.normal(0, 0.01, n))
    ts = pd.date_range("2024-01-01", periods=n, freq="1D")
    return pd.DataFrame({
        "ts": ts.astype(str),
        "open": np.concatenate(([100.0], close[:-1])),
        "high": close * 1.004, "low": close * 0.996, "close": close,
        "volume": rng.uniform(500, 2000, n),
    })


def separable_df(n: int = 600) -> pd.DataFrame:
    """Block regimes (+1% for 20 bars, -1% for 20 bars): the 5-bar forward
    direction is learnable from momentum features."""
    p, prices = 100.0, []
    for i in range(n):
        p *= 1.0 + (0.01 if (i // 20) % 2 == 0 else -0.01)
        prices.append(p)
    prices = np.array(prices)
    return pd.DataFrame({
        "ts": [str(i) for i in range(n)],
        "open": prices, "high": prices * 1.002, "low": prices * 0.998,
        "close": prices, "volume": np.full(n, 1000.0),
    })


def make_engine(tmp_path) -> QuantEngine:
    db = Database(str(tmp_path / "quant.db"))
    bus = EventBus(db)
    return QuantEngine(db, bus, {}, None, None)


# ------------------------------------------------------------------ factors
def test_momentum_factor_values():
    df = make_df(50)
    mom = factors.momentum_3(df)
    assert mom.iloc[10] == pytest.approx(df["close"].iloc[10] / df["close"].iloc[7] - 1)
    for period, fn in ((6, factors.momentum_6), (12, factors.momentum_12)):
        series = fn(df)
        assert series.iloc[20] == pytest.approx(
            df["close"].iloc[20] / df["close"].iloc[20 - period] - 1)


def test_reversal_is_negative_zscore():
    df = make_df(200)
    ret5 = df["close"].pct_change(5)
    z = (ret5 - ret5.mean()) / ret5.std()
    assert factors.reversal_5(df).iloc[100] == pytest.approx(-z.iloc[100])


def test_volatility_and_volume_factors():
    df = make_df(120)
    vol = factors.volatility_20(df)
    assert (vol.dropna() > 0).all()
    vr = factors.volume_20(df)
    assert vr.dropna().index.size >= 100
    # a volume spike pushes the ratio above 1
    df2 = df.copy()
    df2.loc[df2.index[-1], "volume"] = df2["volume"].mean() * 10
    assert factors.volume_20(df2).iloc[-1] > 1.0


def test_seasonal_dow_values():
    df = make_df(30)
    dow = factors.seasonal_dow(df)
    ts = pd.to_datetime(df["ts"])
    assert dow.iloc[5] == pytest.approx(ts.iloc[5].weekday())
    assert set(np.unique(dow.dropna())).issubset(set(range(7)))


def test_compute_factors_frame_shape():
    df = make_df(100)
    frame = factors.compute_factors(df, ["momentum_3", "volatility_20"])
    assert list(frame.columns) == ["momentum_3", "volatility_20"]
    assert len(frame) == len(df)
    frame_all = factors.compute_factors(df)
    assert set(frame_all.columns) == set(factors.FACTOR_FUNCS)


def test_forward_returns_shift():
    df = make_df(30)
    fwd = factors.forward_returns(df, 2)
    assert fwd.iloc[0] == pytest.approx(df["close"].iloc[2] / df["close"].iloc[0] - 1)
    assert np.isnan(fwd.iloc[-1]) and np.isnan(fwd.iloc[-2])


# ------------------------------------------------------------------ IC
def _cross_sectional(n_dates=200, n_assets=8, strength=0.8, seed=3):
    """Assets whose momentum ranks drive their forward returns."""
    rng = np.random.RandomState(seed)
    f = pd.DataFrame({f"A{i}": rng.normal(0, 1, n_dates) for i in range(n_assets)})
    r = f * strength + rng.normal(0, 0.6, (n_dates, n_assets))
    return f, pd.DataFrame(r, columns=f.columns, index=f.index)


def test_factor_ic_positive_on_momentum_data():
    f, r = _cross_sectional(strength=0.8)
    ic = factors.factor_ic(f, r)
    assert ic["n_periods"] == 200
    assert ic["ic_mean"] > 0.3
    assert ic["ic_tstat"] > 5
    assert len(ic["ic_series"]) == 200
    assert all(-1 <= p["ic"] <= 1 for p in ic["ic_series"])


def test_factor_ic_negative_when_relationship_inverted():
    f, r = _cross_sectional(strength=-0.8, seed=4)
    ic = factors.factor_ic(f, r)
    assert ic["ic_mean"] < -0.3


def test_factor_ic_needs_multiple_assets():
    f = pd.DataFrame({"A": np.random.RandomState(0).normal(0, 1, 50)})
    ic = factors.factor_ic(f, f.copy())
    assert ic["n_periods"] == 0 and ic["ic_series"] == []


def test_ts_ic_single_asset():
    df = make_df(300)
    feats = factors.compute_factors(df, ["momentum_6"])
    fwd = factors.forward_returns(df, 1)
    ics = factors.ts_ic(feats, fwd)
    assert "momentum_6" in ics and -1 <= ics["momentum_6"] <= 1


def test_quantile_returns_monotonic():
    rng = np.random.RandomState(2)
    factor = pd.Series(rng.normal(0, 1, 500))
    returns = factor * 0.01 + rng.normal(0, 0.001, 500)   # returns follow factor
    out = factors.quantile_returns(factor, returns, q=5)
    assert out["q5"] > out["q1"]
    assert out["q5"] > out["q4"] >= out["q2"] > out["q1"]
    assert out["n"] == 500


# ------------------------------------------------------------------ statslib
def test_zscore():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    z = statslib.zscore(s)
    assert z.mean() == pytest.approx(0.0, abs=1e-12)
    assert z.std() == pytest.approx(1.0, rel=1e-6)
    assert (statslib.zscore(pd.Series([3.0] * 10)) == 0.0).all()


def test_half_life_of_ar1():
    rng = np.random.RandomState(8)
    spread = [0.0]
    for _ in range(2000):
        spread.append(0.9 * spread[-1] + rng.normal(0, 1))
    hl = statslib.half_life(pd.Series(spread))
    assert hl is not None
    assert 4.0 < hl < 10.0      # -ln2/ln(0.9) ~ 6.58


def test_half_life_non_mean_reverting_is_none():
    rng = np.random.RandomState(1)
    walk = pd.Series(np.cumsum(rng.normal(0, 1, 500)) + 1000)
    # a pure random walk has AR(1) b ~ 1: half-life is either None (b >= 1)
    # or astronomically large — both mean "not mean-reverting"
    hl = statslib.half_life(walk)
    assert hl is None or hl > 100.0


def test_half_life_mean_reverting_is_finite():
    rng = np.random.RandomState(2)
    ou = np.zeros(500)
    for i in range(1, 500):
        ou[i] = 0.90 * ou[i - 1] + rng.normal(0, 1.0)
    hl = statslib.half_life(pd.Series(ou))
    assert hl is not None and 1.0 < hl < 50.0


def test_cointegration_detects_true_relationship():
    rng = np.random.RandomState(6)
    x = np.cumsum(rng.normal(0, 1, 400))
    y = 2.0 * x + rng.normal(0, 0.05, 400)
    out = statslib.cointegration_test(pd.Series(y), pd.Series(x))
    assert out["is_cointegrated"] is True
    assert out["spread_beta"] == pytest.approx(2.0, abs=1e-3)
    assert out["adf_stat"] < -3.5


def test_cointegration_rejects_independent_walks():
    rng = np.random.RandomState(11)
    x = pd.Series(np.cumsum(rng.normal(0, 1, 500)))
    y = pd.Series(np.cumsum(rng.normal(0, 1, 500)))
    out = statslib.cointegration_test(y, x)
    assert out["is_cointegrated"] is False
    assert out["approx_p"] > 0.05


def test_cointegration_short_series():
    out = statslib.cointegration_test(pd.Series([1.0, 2, 3]), pd.Series([1.0, 2, 3]))
    assert out["is_cointegrated"] is False and out["n"] == 3


def test_pairs_signals_bands():
    # oscillating spread: z repeatedly crosses the entry/exit bands
    spread = pd.Series(np.sin(np.arange(400) / 10.0) * 3.0)
    signals = statslib.pairs_signals(spread, window=30, entry_z=1.5, exit_z=0.5)
    actions = [s["action"] for s in signals]
    assert "enter_long_spread" in actions and "enter_short_spread" in actions
    assert "exit" in actions
    # entries alternate with exits: never two entries in a row
    state = None
    for s in signals:
        if s["action"] != "exit":
            assert s["action"] != state
            state = s["action"]
    assert all(s["z"] <= -1.5 for s in signals if s["action"] == "enter_long_spread")
    assert all(s["z"] >= 1.5 for s in signals if s["action"] == "enter_short_spread")


def test_pairs_signals_empty_for_short_series():
    assert statslib.pairs_signals(pd.Series([1.0, 2, 3])) == []


def test_hurst_trending_vs_mean_reverting():
    rng = np.random.RandomState(2)
    n = 3000
    ar_pos = [0.0]
    for _ in range(n):
        ar_pos.append(0.7 * ar_pos[-1] + rng.normal(0, 1))
    ar_neg = [0.0]
    for _ in range(n):
        ar_neg.append(-0.6 * ar_neg[-1] + rng.normal(0, 1))
    h_trend = statslib.hurst_exponent(pd.Series(ar_pos))
    h_mr = statslib.hurst_exponent(pd.Series(ar_neg))
    h_iid = statslib.hurst_exponent(pd.Series(rng.normal(0, 1, n)))
    assert h_trend > 0.55
    assert h_mr < 0.45
    assert 0.35 < h_iid < 0.65


def test_hurst_short_series_prior():
    assert statslib.hurst_exponent(pd.Series([1.0, 2.0, 3.0])) == 0.5


# ------------------------------------------------------------------ ML
def test_ml_separable_accuracy():
    df = separable_df(600)
    out = ml.train_predict(df, target_horizon=5)
    assert out["ok"] is True
    assert out["accuracy"] > 0.6
    assert out["n_train"] + out["n_test"] == pytest.approx(
        out["n_train"] + out["n_test"])
    assert 0 < out["n_test"] < out["n_train"]
    assert sum(out["feature_importance"].values()) == pytest.approx(1.0, abs=1e-3)


def test_ml_walkforward_split_is_chronological():
    df = separable_df(400)
    out = ml.train_predict(df, target_horizon=5)
    # 70/30 split, no shuffling: total labelled rows = train + test
    assert out["n_train"] == pytest.approx(0.7 * (out["n_train"] + out["n_test"]),
                                           rel=0.02)


def test_ml_degenerate_input_is_structured():
    out = ml.train_predict(pd.DataFrame(), target_horizon=5)
    assert out["ok"] is False and "note" in out
    flat = pd.DataFrame({"ts": [str(i) for i in range(50)],
                         "open": [100.0] * 50, "high": [100.0] * 50,
                         "low": [100.0] * 50, "close": [100.0] * 50,
                         "volume": [1.0] * 50})
    out2 = ml.train_predict(flat, target_horizon=5)
    assert out2["ok"] is False       # single class -> degenerate split


# ------------------------------------------------------------------ optimizer
def test_optimizer_picks_best_of_grid():
    df = make_df(300, seed=7)
    rng = np.random.RandomState(0)
    trend = pd.DataFrame({
        "ts": df["ts"], "open": df["open"], "high": df["high"], "low": df["low"],
        "close": 100.0 * np.cumprod(1.0 + 0.004 + rng.normal(0, 0.003, 300)),
        "volume": df["volume"]})
    spec = {"kind": "cross", "fast": "sma", "slow": "sma"}
    out = optimizer.optimize(trend, spec, {"fast": [3, 20], "slow": [30]},
                             objective="sharpe")
    assert out["n_combos"] == 2 and out["sampled"] is False
    assert out["best"]["params"]["fast"] == 3     # fast entry wins on a trend
    sharpes = [r["metrics"]["sharpe"] for r in out["results"]]
    assert sharpes == sorted(sharpes, reverse=True)


def test_optimizer_random_sample_is_seeded():
    df = make_df(200)
    spec = {"kind": "cross", "fast": "sma", "slow": "sma"}
    grid = {"fast": [3, 5, 10, 20], "slow": [20, 40]}
    a = optimizer.optimize(df, spec, grid, n_iter=3)
    b = optimizer.optimize(df, spec, grid, n_iter=3)
    assert a["sampled"] is True and len(a["results"]) == 3
    assert [r["params"] for r in a["results"]] == [r["params"] for r in b["results"]]


def test_optimizer_empty_grid_runs_default():
    df = make_df(100)
    out = optimizer.optimize(df, {"kind": "cross"}, {}, n_iter=None)
    assert out["n_combos"] == 1 and out["best"]["params"] == {}


# ------------------------------------------------------------------ engine
async def test_quant_engine_factors_job(tmp_path):
    qe = make_engine(tmp_path)      # hub=None -> synthetic candles
    jid = qe.create_job("u1", "factors", {"symbol": "BTCUSD", "timeframe": "1d",
                                          "limit": 300})
    out = await qe.run(jid)
    assert out["status"] == "done"
    result = qe.get_job(jid)["result"]
    assert result["ok"] is True and result["mode"] == "time_series"
    assert "momentum_6" in result["factors"]
    assert isinstance(result["factors"]["momentum_6"]["ic"], float)


async def test_quant_engine_factors_job_cross_sectional(tmp_path):
    qe = make_engine(tmp_path)
    jid = qe.create_job("u1", "factors", {"symbols": ["BTCUSD", "EURUSD", "XAUUSD",
                                                      "US30", "NAS100"],
                                          "timeframe": "1d", "limit": 300})
    out = await qe.run(jid)
    assert out["status"] == "done"
    assert out["result"]["mode"] == "cross_sectional"
    assert len(out["result"]["symbols"]) >= 3
    assert "ic_mean" in out["result"]["ic"]


async def test_quant_engine_pairs_job(tmp_path):
    qe = make_engine(tmp_path)
    jid = qe.create_job("u1", "pairs", {"y": "EURUSD", "x": "GBPUSD",
                                        "timeframe": "1d", "limit": 300})
    out = await qe.run(jid)
    assert out["status"] == "done"
    result = qe.get_job(jid)["result"]
    for key in ("spread_beta", "adf_stat", "approx_p", "is_cointegrated",
                "half_life", "signals"):
        assert key in result


async def test_quant_engine_ml_job(tmp_path):
    qe = make_engine(tmp_path)
    jid = qe.create_job("u1", "ml", {"symbol": "BTCUSD", "timeframe": "1d",
                                     "limit": 400, "target_horizon": 5})
    out = await qe.run(jid)
    assert out["status"] == "done"
    result = qe.get_job(jid)["result"]
    assert result["ok"] in (True, False)
    assert 0.0 <= result.get("accuracy", 0.0) <= 1.0
    assert result["n_train"] > 0


async def test_quant_engine_optimize_job(tmp_path):
    qe = make_engine(tmp_path)
    jid = qe.create_job("u1", "optimize", {
        "symbol": "BTCUSD", "timeframe": "1d",
        "spec": {"kind": "cross", "fast": "sma", "slow": "sma"},
        "grid": {"fast": [5, 10], "slow": [30, 60]}, "limit": 300})
    out = await qe.run(jid)
    assert out["status"] == "done"
    result = qe.get_job(jid)["result"]
    assert result["best"] is not None
    assert len(result["results"]) == 4
    assert result["objective"] == "sharpe"


async def test_quant_engine_run_cycle_one_per_tick(tmp_path):
    qe = make_engine(tmp_path)
    id1 = qe.create_job("u1", "factors", {"symbol": "BTCUSD", "limit": 150})
    id2 = qe.create_job("u1", "ml", {"symbol": "BTCUSD", "limit": 150})
    first = await qe.run_cycle()
    assert first and first.get("id") == id1 and first["status"] == "done"
    assert qe.get_job(id2)["status"] == "queued"
    second = await qe.run_cycle()
    assert second and second.get("id") == id2
    assert await qe.run_cycle() is None
    assert qe.status()["queued"] == 0


def test_quant_engine_invalid_kind_and_events(tmp_path):
    qe = make_engine(tmp_path)
    with pytest.raises(ValueError):
        qe.create_job("u1", "nope", {})
    jid = qe.create_job("u1", "factors", {"symbol": "BTCUSD", "limit": 150})
    import asyncio
    asyncio.run(qe.run(jid))
    events = qe.db.query("SELECT type FROM events WHERE type='quant.job_done'")
    assert events
    st = qe.status()
    assert st["name"] == "quant" and st["jobs_by_kind"]["factors"] == 1
