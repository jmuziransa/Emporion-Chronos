"""The honest backtest engine (Plan §52) — simulated truth, labeled as
such, always.

The engine's honesty rules (each one is tested):

- No lookahead: a signal computed on bar N's close fills at bar N+1's
  open, worsened by the cost model — never at the close that produced the
  signal (§52.2).
- Every cost is paid: commission per lot, slippage in ticks, half the
  spread on entry and exit. An optimistic fill model flatters exactly the
  record the certificates sign (§54.2's pessimism, applied to history).
- Strategies are target-position functions (the same shape as the copy
  engine's §46 model): `target(bars) -> lots`. The engine converges the
  book to the target each bar — a strategy can never place a raw order
  inside a backtest.
- Every trade records MAE/MFE (max adverse/favorable excursion) — the
  numbers §37's risk score consumes.
- Results carry `truth_label: "simulated"` and a content hash: the golden
  snapshot (§52.10) — deterministic inputs produce a deterministic hash,
  and a changed engine shows up as a changed hash, never silently.
- Walk-forward (§52.4): the optimizer sees the in-sample window only;
  the engine slices the series before either can touch the out-of-sample
  months. 16 folds for a 5-year monthly shape (12 in / 3 out / roll 3).
- Monte Carlo (§52.6): bootstrap the trade series for the drawdown and
  terminal-equity distributions — the risk numbers are ranges, not
  point estimates.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

TRUTH_LABEL = "simulated"


@dataclass(frozen=True)
class CostModel:
    """§52.3: the cost model every simulated fill pays — the defaults are
    the retail-forex floor (0.07 lots commission etc. per the plan's
    worked examples), never zero."""
    commission_per_lot: float = 7.0      # round turn, account currency
    slippage_ticks: float = 0.5
    tick_size: float = 0.0001
    spread_ticks: float = 1.0


@dataclass(frozen=True)
class SimBar:
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class SimTrade:
    side: str
    qty: float
    entry_time: int
    entry_price: float
    exit_time: int | None = None
    exit_price: float | None = None
    pnl: float = 0.0                 # after all costs
    costs: float = 0.0
    mae: float = 0.0                 # max adverse excursion, price units
    mfe: float = 0.0                 # max favorable excursion
    truth_label: str = TRUTH_LABEL


StrategyFn = Callable[[Sequence[SimBar]], float]   # bars -> target lots


@dataclass
class BacktestResult:
    trades: list[SimTrade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)
    stats: dict[str, float] = field(default_factory=dict)
    truth_label: str = TRUTH_LABEL

    def canonical(self) -> str:
        """The deterministic serialization the golden snapshot hashes."""
        payload = {
            "trades": [[t.side, round(t.qty, 9), t.entry_time, round(t.entry_price, 9),
                        t.exit_time, round(t.exit_price or 0.0, 9), round(t.pnl, 9),
                        round(t.costs, 9), round(t.mae, 9), round(t.mfe, 9)] for t in self.trades],
            "equity_curve": [round(e, 6) for e in self.equity_curve],
            "stats": {k: round(v, 9) for k, v in sorted(self.stats.items())},
            "truth_label": self.truth_label,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def content_hash(self) -> str:
        return hashlib.sha256(self.canonical().encode()).hexdigest()


class Backtester:
    def __init__(self, starting_equity: float = 10_000.0,
                 cost_model: CostModel = CostModel()) -> None:
        self.starting_equity = starting_equity
        self.costs = cost_model

    # -- the single honest path ------------------------------------------------

    def run(self, bars: Sequence[SimBar], strategy: StrategyFn) -> BacktestResult:
        """Event-driven over closed bars: signal on close N, fill at open
        N+1. The strategy sees exactly the bars to N — the engine slices,
        the strategy cannot reach forward."""
        result = BacktestResult()
        equity = self.starting_equity
        position = 0.0                    # signed lots
        entry_price = 0.0
        entry_time = 0
        costs_open = 0.0
        mae = mfe = 0.0
        half_spread = self.costs.spread_ticks * self.costs.tick_size / 2.0

        for i in range(1, len(bars)):
            prev, nxt = bars[i - 1], bars[i]

            # (1) the fill for the signal computed on prev's close lands at
            # nxt's open — worse by slippage in the order's direction
            visible = bars[:i]            # the engine's slice (§52.10)
            target = float(strategy(visible))
            delta = target - position
            if abs(delta) > 1e-9:
                fill_price = nxt.open + (self.costs.slippage_ticks * self.costs.tick_size
                                        if delta > 0 else -self.costs.slippage_ticks * self.costs.tick_size)
                trade_costs = (abs(delta) * self.costs.commission_per_lot
                               + abs(delta) * (self.costs.slippage_ticks * self.costs.tick_size))
                # closing an open trade realizes it
                if position != 0 and (position > 0) != (delta > 0):
                    close_qty = min(abs(delta), abs(position))
                    exit_price = fill_price - (half_spread if position > 0 else -half_spread)
                    trade_costs += close_qty * (2 * half_spread + self.costs.commission_per_lot)
                    trade = SimTrade(
                        side="buy" if position > 0 else "sell", qty=abs(position),
                        entry_time=entry_time, entry_price=entry_price,
                        exit_time=nxt.time, exit_price=exit_price,
                        costs=costs_open + trade_costs, mae=mae, mfe=mfe)
                    direction = 1.0 if trade.side == "buy" else -1.0
                    trade.pnl = ((exit_price - entry_price) * direction * trade.qty
                                 - trade.costs)
                    equity += trade.pnl
                    result.trades.append(trade)
                    mae = mfe = 0.0
                # opening toward the new target
                if target != 0 and (position == 0 or (target > 0) == (position > 0)):
                    entry_price = fill_price
                    entry_time = nxt.time
                    costs_open = abs(delta) * self.costs.commission_per_lot
                position = target

            # (2) the open trade's excursions — MAE/MFE from this bar's range
            if position != 0:
                direction = 1.0 if position > 0 else -1.0
                mfe = max(mfe, (bars[i].high - entry_price) * direction)
                mae = max(mae, (entry_price - bars[i].low) * direction)
            result.equity_curve.append(round(equity, 6))

        # (3) the series ends: the open position marks to the final close
        # (with the spread and commission paid) — an open trade is not an
        # invisible trade; it is the last one on the record
        if position != 0 and bars:
            last = bars[-1]
            exit_price = last.close - (half_spread if position > 0 else -half_spread)
            trade_costs = abs(position) * (2 * half_spread + self.costs.commission_per_lot)
            trade = SimTrade(
                side="buy" if position > 0 else "sell", qty=abs(position),
                entry_time=entry_time, entry_price=entry_price,
                exit_time=last.time, exit_price=exit_price,
                costs=costs_open + trade_costs, mae=mae, mfe=mfe)
            direction = 1.0 if trade.side == "buy" else -1.0
            trade.pnl = ((exit_price - entry_price) * direction * trade.qty) - trade.costs
            equity += trade.pnl
            result.trades.append(trade)
            result.equity_curve.append(round(equity, 6))

        result.stats = self._stats(result, len(bars))
        return result

    # -- statistics ---------------------------------------------------------------

    def _stats(self, result: BacktestResult, bar_count: int) -> dict[str, float]:
        trades = result.trades
        equity = result.equity_curve or [self.starting_equity]
        final = equity[-1]
        total_return = (final / self.starting_equity) - 1.0
        peak = equity[0]
        max_dd = 0.0
        for e in equity:
            peak = max(peak, e)
            max_dd = max(max_dd, (peak - e) / peak if peak > 0 else 0.0)
        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]
        gross_win = sum(t.pnl for t in wins)
        gross_loss = abs(sum(t.pnl for t in losses))
        # Sharpe on per-bar equity returns, annualization left to the caller
        # (bars per year varies by timeframe) — the stat is labeled
        rets = []
        for i in range(1, len(equity)):
            if equity[i - 1] > 0:
                rets.append(equity[i] / equity[i - 1] - 1.0)
        sharpe = 0.0
        if len(rets) > 2:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
            sharpe = (mean / var ** 0.5) if var > 0 else 0.0
        return {
            "starting_equity": self.starting_equity, "final_equity": round(final, 2),
            "total_return_pct": round(total_return * 100, 4),
            "max_drawdown_pct": round(max_dd * 100, 4),
            "sharpe_per_bar": round(sharpe, 6), "trades": len(trades),
            "win_rate_pct": round(100 * len(wins) / len(trades), 2) if trades else 0.0,
            "profit_factor": round(gross_win / gross_loss, 4) if gross_loss > 0 else float(gross_win > 0),
            "costs_paid": round(sum(t.costs for t in trades), 2),
            "bars": bar_count,
        }

    # -- walk-forward (§52.4) ------------------------------------------------------

    def walk_forward(self, bars: Sequence[SimBar],
                     optimize: Callable[[Sequence[SimBar]], StrategyFn],
                     in_sample: float = 0.20, out_of_sample: float = 0.05,
                     roll: float = 0.05) -> list[BacktestResult]:
        """§52.4's shape over any series length: a rolling in-sample
        window (20% of the series — 12 of 60 months), each out-of-sample
        slice 5% (3 months), rolling 5% — 16 folds for the plan's 5-year
        shape. `optimize` receives ONLY the rolling in-sample window; the
        engine itself runs the strategy on the out-of-sample slice and
        the fold results are OOS-only — the record the certificates
        would sign."""
        n = len(bars)
        in_len = int(n * in_sample)
        oos_len = int(n * out_of_sample)
        roll_len = max(1, int(n * roll))
        results: list[BacktestResult] = []
        cut = in_len
        while cut + oos_len <= n:
            strategy = optimize(bars[cut - in_len:cut])   # the rolling window, nothing beyond
            results.append(self.run(bars[cut:cut + oos_len], strategy))
            cut += roll_len
        return results

    # -- Monte Carlo (§52.6) ---------------------------------------------------------

    def monte_carlo(self, trades: Sequence[SimTrade], runs: int = 1000,
                    seed: int = 11) -> dict[str, Any]:
        """Bootstrap the trade P&L series: the equity path is re-walked
        with replacement — the drawdown and terminal equity become
        distributions, because they are (§52.6: point estimates hide the
        left tail)."""
        rng = random.Random(seed)
        pnls = [t.pnl for t in trades]
        if not pnls:
            return {"runs": 0, "note": "no trades to resample"}
        terminals: list[float] = []
        draws: list[float] = []
        for _ in range(runs):
            equity = self.starting_equity
            peak = equity
            max_dd = 0.0
            for _ in range(len(pnls)):
                equity += rng.choice(pnls)
                peak = max(peak, equity)
                max_dd = max(max_dd, (peak - equity) / peak if peak > 0 else 0.0)
            terminals.append(equity)
            draws.append(max_dd)
        terminals.sort()
        draws.sort()

        def pct(values: list[float], p: float) -> float:
            return values[min(len(values) - 1, int(p * len(values)))]

        return {
            "runs": runs, "truth_label": TRUTH_LABEL,
            "terminal_p5": round(pct(terminals, 0.05), 2),
            "terminal_p50": round(pct(terminals, 0.50), 2),
            "terminal_p95": round(pct(terminals, 0.95), 2),
            "max_dd_p50_pct": round(pct(draws, 0.50) * 100, 4),
            "max_dd_p95_pct": round(pct(draws, 0.95) * 100, 4),
        }
