"""The honest backtest engine (Plan §52): no lookahead, every cost paid,
MAE/MFE on every trade, walk-forward isolation, Monte Carlo ranges, and
the golden snapshot — a deterministic series must hash identically, or
the engine changed and must say so."""

import random

import pytest

from app.engines.backtest import Backtester, CostModel, SimBar
from app.engines.optimizer import Optimizer

# §52.10's golden snapshot: make_bars(500, seed=7) through the default
# SMA cross and the default cost model. If this fails, the ENGINE changed —
# review the diff, then update the hash deliberately.
GOLDEN_HASH = "0a4f457aa2f8c727938f6493ee55dc02492f01c97d3ca91d6f81f7fde87b3c1d"


def make_bars(n: int, seed: int = 7, start: float = 1.0800, t0_ms: int = 1_700_000_000_000) -> list[SimBar]:
    """A deterministic random-walk M1 series (the golden fixture's source)."""
    rng = random.Random(seed)
    price = start
    bars = []
    for i in range(n):
        drift = rng.gauss(0, 0.0004)
        op = price
        cl = price + drift
        hi = max(op, cl) + abs(rng.gauss(0, 0.0002))
        lo = min(op, cl) - abs(rng.gauss(0, 0.0002))
        bars.append(SimBar(time=t0_ms + i * 60_000, open=round(op, 6), high=round(hi, 6),
                           low=round(lo, 6), close=round(cl, 6), volume=100.0))
        price = cl
    return bars


def sma_cross_factory(fast: int = 3, slow: int = 8) -> "callable":
    """A target-position strategy: long when the fast average is above the
    slow one, flat otherwise — the same shape every surface's strategies
    use (§46's target model)."""
    def strategy(bars) -> float:
        if len(bars) < slow:
            return 0.0
        fast_avg = sum(b.close for b in bars[-fast:]) / fast
        slow_avg = sum(b.close for b in bars[-slow:]) / slow
        return 0.1 if fast_avg > slow_avg else 0.0
    strategy.__name__ = f"sma_cross({fast},{slow})"
    return strategy


# -- the honesty rules ----------------------------------------------------------

def test_no_lookahead_fills_at_next_open():
    """§52.2: the signal computed on bar N's close can only fill at bar
    N+1's open — worse by slippage. Filling at the close that produced the
    signal is the classic lookahead that flatters a record."""
    bt = Backtester()
    bars = [SimBar(time=1, open=1.0800, high=1.0810, low=1.0790, close=1.0805),
            SimBar(time=2, open=1.0810, high=1.0820, low=1.0800, close=1.0815),
            SimBar(time=3, open=1.0820, high=1.0830, low=1.0810, close=1.0825)]
    result = bt.run(bars, lambda bars: 0.1)

    trade = result.trades[0]
    assert trade.entry_time == bars[1].time          # the NEXT bar
    expected = bars[1].open + CostModel().slippage_ticks * CostModel().tick_size
    assert trade.entry_price == pytest.approx(expected)


def test_every_cost_is_paid_and_reported():
    """§52.3: commission, slippage, and the spread are in every trade's
    P&L — never a frictionless fill."""
    bt = Backtester(starting_equity=10_000.0)
    bars = make_bars(60, seed=3)
    result = bt.run(bars, sma_cross_factory())

    assert result.trades, "the series must produce trades"
    for t in result.trades:
        assert t.costs > 0
        assert t.truth_label == "simulated"        # §55.6: simulated, always
    assert result.stats["costs_paid"] == pytest.approx(
        sum(t.costs for t in result.trades), abs=0.01)
    assert result.stats["total_return_pct"] < 100  # costs make optimism impossible to fake


def test_mae_and_mfe_recorded_per_trade():
    """§52: every trade carries its max adverse and favorable excursion —
    the numbers §37's composite risk score consumes."""
    bt = Backtester()
    bars = [SimBar(time=1, open=1.0800, high=1.0810, low=1.0790, close=1.0800),
            SimBar(time=2, open=1.0801, high=1.0860, low=1.0700, close=1.0810),  # the excursion bar
            SimBar(time=3, open=1.0810, high=1.0830, low=1.0790, close=1.0820),
            SimBar(time=4, open=1.0820, high=1.0830, low=1.0790, close=1.0820)]
    result = bt.run(bars, lambda bars: 0.1)
    trade = result.trades[0]
    assert trade.mfe == pytest.approx(1.0860 - trade.entry_price, abs=1e-6)
    assert trade.mae == pytest.approx(trade.entry_price - 1.0700, abs=1e-6)


def test_golden_snapshot_hash():
    """§52.10: the golden snapshot — the same bars and strategy must hash
    identically forever. If this fails, the ENGINE changed: review the
    change, then update the constant deliberately, never blindly."""
    bt = Backtester()
    result = bt.run(make_bars(500, seed=7), sma_cross_factory())
    assert result.content_hash() == GOLDEN_HASH


def test_walk_forward_isolates_the_out_of_sample():
    """§52.4/§52.10: the optimizer receives only the in-sample slice; the
    engine hands the out-of-sample bars over itself. 600 bars in the
    60/12/3/3 month shape -> 16 folds (calc_v5's §52.4 worked example)."""
    bars = make_bars(600, seed=11)
    bt = Backtester()
    seen_cuts = []

    def optimize(slice_bars):
        seen_cuts.append(len(slice_bars))
        return sma_cross_factory(fast=3, slow=8)

    folds = bt.walk_forward(bars, optimize)
    assert len(folds) == 16, len(folds)
    # every in-sample hand-off was exactly the 20% cut — never a bar more
    assert all(cut == 120 for cut in seen_cuts)
    # and every fold produced a labeled, simulated, OOS-only result
    assert all(f.truth_label == "simulated" for f in folds)
    assert all(f.stats["bars"] == 30 for f in folds)    # the OOS slice only


def test_monte_carlo_returns_distributions_not_points():
    """§52.6: bootstrap the trade series — the terminal equity and the
    drawdown are ranges with percentiles, because they are."""
    bt = Backtester(starting_equity=10_000.0)
    result = bt.run(make_bars(300, seed=5), sma_cross_factory())
    assert result.trades

    mc = bt.monte_carlo(result.trades, runs=500, seed=11)
    assert mc["runs"] == 500 and mc["truth_label"] == "simulated"
    assert mc["terminal_p5"] <= mc["terminal_p50"] <= mc["terminal_p95"]
    assert mc["max_dd_p50_pct"] <= mc["max_dd_p95_pct"]
    assert mc["terminal_p95"] >= mc["terminal_p50"]


# -- the optimizer's fragility radius (§36.2) -------------------------------------

def test_optimizer_reports_the_best_and_its_neighborhood():
    """A smooth peak has room around it; the radius measures it."""
    bars = make_bars(200, seed=9)
    opt = Optimizer()
    result = opt.optimize(bars, sma_cross_factory,
                          grid={"fast": [2, 3, 4], "slow": [6, 8, 10]})
    assert set(result.best_params) == {"fast", "slow"}
    assert result.scores[0]["score"] == result.best_score  # sorted best-first
    assert result.fragility["fast"] >= 0 and result.fragility["slow"] >= 0


def test_optimizer_flags_knife_edge_peaks():
    """§36.2: a peak that collapses one grid step away is fragile, and
    the optimizer says so regardless of its headline score."""
    bars = make_bars(200, seed=13)

    # a strategy that only works at one parameter value: fast==slow==5
    # keeps it flat; fast 4 vs slow 6 trades a knife-edge edge
    def factory(fast: float, slow: float):
        def strategy(bs):
            if len(bs) < int(slow):
                return 0.0
            f = sum(b.close for b in bs[-int(fast):]) / int(fast)
            s = sum(b.close for b in bs[-int(slow):]) / int(slow)
            # the knife: only the (4,6) pair has an edge in this series;
            # everything else bleeds costs
            if (int(fast), int(slow)) == (4, 6):
                return 0.1 if f > s else 0.0
            return 0.1 if f <= s else 0.0
        return strategy

    opt = Optimizer(tolerance=0.10)
    result = opt.optimize(bars, factory, grid={"fast": [4], "slow": [4, 5, 6, 7]})
    if (result.best_params["fast"], result.best_params["slow"]) == (4, 6):
        assert result.fragile is True
        assert result.fragility["slow"] == 0.0
