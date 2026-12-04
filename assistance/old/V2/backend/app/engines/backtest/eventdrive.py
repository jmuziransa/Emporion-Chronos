"""Event-driven bar-by-bar backtest simulator.

`simulate(df, strategy, config)` walks candles one bar at a time through a
realistic micro-structure model:

  * market orders fill at the NEXT bar's open (plus `latency_bars` delay),
    paying half-spread + slippage (bps) in the adverse direction
  * limit orders fill when the bar range crosses the limit price
    (buy limit at low <= price, fill at min(open, price))
  * commissions are charged per side on notional (commission_bps)
  * fill_ratio simulates partial fills (0..1 of the intended size)
  * SL / TP / trailing stops / brackets are emulated intrabar
    (SL checked first — the conservative assumption)
  * positions are netted with an average entry price; pyramiding off by
    default; opposite signals reverse the position
  * close_partial(fraction or volume) reduces the open position and books
    the realised chunk as a trade

`strategy` may be:
  * a builder config dict        -> evaluated with the lab rule DSL
  * a callable df -> intents     -> custom python strategy functions
  * a list of intents           -> precomputed (e.g. from the sandbox)

Every intent: {"action": buy|sell|close|close_partial, "size_pct": float,
"bar_ts" | "bar_index": ..., optional order_type/limit_price/sl/tp/
sl_pct/tp_pct/trail_pct/fraction}.
"""
from __future__ import annotations

from typing import Any, Callable

import pandas as pd

from ..lab import builder as builder_mod
from . import metrics as metrics_mod

__all__ = ["simulate", "EventSimulator"]

_EPS = 1e-12


def _intents_from(strategy: Any, df: pd.DataFrame) -> list[dict]:
    """Normalise every accepted strategy form into an intent list."""
    if isinstance(strategy, dict):
        return builder_mod.evaluate(strategy, df)
    if callable(strategy):
        out = strategy(df)
        return list(out) if isinstance(out, (list, tuple)) else []
    if isinstance(strategy, list):
        return strategy
    return []


class _Position:
    """Netted position with average entry price."""

    __slots__ = ("side", "units", "avg_price", "entry_ts", "entry_bar",
                 "entry_commission", "sl", "tp", "trail_pct", "trail_peak")

    def __init__(self, side: str, units: float, price: float, ts: str, bar: int,
                 commission: float):
        self.side = side                    # "long" | "short"
        self.units = units
        self.avg_price = price
        self.entry_ts = ts
        self.entry_bar = bar
        self.entry_commission = commission
        self.sl: float | None = None
        self.tp: float | None = None
        self.trail_pct: float | None = None
        self.trail_peak = price

    def add(self, units: float, price: float, commission: float) -> None:
        """Pyramid: units are blended into the average price."""
        total = self.units + units
        if total > 0:
            self.avg_price = (self.avg_price * self.units + price * units) / total
        self.units = total
        self.entry_commission += commission


class EventSimulator:
    """The stateful core — exposed for advanced/test use."""

    def __init__(self, df: pd.DataFrame, config: dict | None = None):
        cfg = dict(config or {})
        self.df = df.reset_index(drop=True)
        self.capital = float(cfg.get("capital", 100_000.0))
        self.spread_bps = float(cfg.get("spread_bps", 0.0))
        self.commission_bps = float(cfg.get("commission_bps", 0.0))
        self.slippage_bps = float(cfg.get("slippage_bps", 0.0))
        self.latency_bars = max(int(cfg.get("latency_bars", 0)), 0)
        self.fill_ratio = min(max(float(cfg.get("fill_ratio", 1.0)), 0.0), 1.0)
        self.allow_pyramiding = bool(cfg.get("allow_pyramiding", False))
        self.periods_per_year = int(cfg.get("periods_per_year", 365))
        self.symbol = str(cfg.get("symbol", "BACKTEST"))
        # global bracket defaults applied to every entry
        self.sl_pct = cfg.get("sl_pct")
        self.tp_pct = cfg.get("tp_pct")
        self.trailing_pct = cfg.get("trailing_pct") or cfg.get("trail_pct")

        self.cash = self.capital
        self.position: _Position | None = None
        self.trades: list[dict] = []
        self.equity_curve: list[float] = [self.capital]
        self.pending: list[dict] = []
        self._seq = 0

        ts = df["ts"].astype(str).tolist() if "ts" in df.columns else \
            [str(i) for i in range(len(df))]
        self.ts = ts
        self.ts_index = {str(t): i for i, t in enumerate(ts)}

    # ------------------------------------------------------------ price model
    def _buy_price(self, raw: float) -> float:
        return raw * (1.0 + (self.spread_bps / 2.0 + self.slippage_bps) / 10_000.0)

    def _sell_price(self, raw: float) -> float:
        return raw * (1.0 - (self.spread_bps / 2.0 + self.slippage_bps) / 10_000.0)

    def _commission(self, notional: float) -> float:
        return abs(notional) * self.commission_bps / 10_000.0

    def equity(self, price: float) -> float:
        if self.position is None:
            return self.cash
        pos = self.position
        if pos.side == "long":
            return self.cash + pos.units * price
        return self.cash - pos.units * price

    # ------------------------------------------------------------ order entry
    def _open(self, side: str, units: float, price: float, bar: int,
              intent: dict) -> None:
        commission = self._commission(units * price)
        if side == "long":
            self.cash -= units * price + commission
        else:
            self.cash += units * price - commission
        pos = _Position(side, units, price, self.ts[bar], bar, commission)
        # bracket from intent or global defaults
        sl = intent.get("sl")
        tp = intent.get("tp")
        sl_pct = intent.get("sl_pct", self.sl_pct)
        tp_pct = intent.get("tp_pct", self.tp_pct)
        trail = intent.get("trail_pct", intent.get("trailing_pct", self.trailing_pct))
        if sl is not None:
            pos.sl = float(sl)
        elif sl_pct:
            pos.sl = price * (1.0 - float(sl_pct) / 100.0) if side == "long" \
                else price * (1.0 + float(sl_pct) / 100.0)
        if tp is not None:
            pos.tp = float(tp)
        elif tp_pct:
            pos.tp = price * (1.0 + float(tp_pct) / 100.0) if side == "long" \
                else price * (1.0 - float(tp_pct) / 100.0)
        if trail is not None:
            pos.trail_pct = float(trail)
        self.position = pos

    def _close(self, fraction: float, price: float, bar: int, reason: str) -> dict | None:
        """Close `fraction` of the open position; books a trade record."""
        pos = self.position
        if pos is None or pos.units <= _EPS or fraction <= 0:
            return None
        fraction = min(fraction, 1.0)
        units = pos.units * fraction
        exit_price = self._sell_price(price) if pos.side == "long" else self._buy_price(price)
        commission = self._commission(units * exit_price)
        if pos.side == "long":
            self.cash += units * exit_price - commission
        else:
            self.cash -= units * exit_price + commission
        entry_commission = pos.entry_commission * fraction
        direction = 1.0 if pos.side == "long" else -1.0
        pnl = direction * units * (exit_price - pos.avg_price) - commission - entry_commission
        notional = units * pos.avg_price
        self._seq += 1
        trade = {
            "id": f"t{self._seq}",
            "symbol": self.symbol,
            "side": pos.side,
            "size": round(units, 8),
            "entry_price": round(pos.avg_price, 8),
            "exit_price": round(exit_price, 8),
            "entry_ts": pos.entry_ts,
            "exit_ts": self.ts[bar],
            "bars_held": max(bar - pos.entry_bar, 0),
            "pnl": round(pnl, 6),
            "pnl_pct": round(pnl / notional * 100.0, 6) if notional > 0 else 0.0,
            "reason": reason,
        }
        self.trades.append(trade)
        pos.entry_commission -= entry_commission
        pos.units -= units
        if pos.units <= _EPS or fraction >= 1.0:
            self.position = None
        return trade

    # ------------------------------------------------------------ core loop
    def _market_fill(self, order: dict, bar: int) -> None:
        intent = order["intent"]
        action = intent["action"]
        raw = float(self.df["open"].iloc[bar])
        if action in ("buy", "sell"):
            side = "long" if action == "buy" else "short"
            price = self._buy_price(raw) if side == "long" else self._sell_price(raw)
            pos = self.position
            if pos is not None and pos.side == side:
                if not self.allow_pyramiding:
                    return
                units = self._target_units(intent, price)
                if units > 0:
                    commission = self._commission(units * price)
                    if side == "long":
                        self.cash -= units * price + commission
                    else:
                        self.cash += units * price - commission
                    pos.add(units, price, commission)
                return
            if pos is not None and pos.side != side:
                self._close(1.0, raw, bar, "reverse")
            units = self._target_units(intent, price)
            if units > 0:
                self._open(side, units, price, bar, intent)
        elif action == "close":
            self._close(1.0, raw, bar, "signal_close")
        elif action == "close_partial":
            fraction = self._partial_fraction(intent)
            self._close(fraction, raw, bar, "partial_close")

    def _target_units(self, intent: dict, price: float) -> float:
        size_pct = float(intent.get("size_pct", 2.0) or 0.0)
        equity = self.equity(price)
        if equity <= 0 or price <= 0 or size_pct <= 0:
            return 0.0
        units = equity * min(size_pct, 100.0) / 100.0 / price
        units *= self.fill_ratio
        # no leverage: cap the new position notional at current equity
        return min(units, equity / price)

    def _partial_fraction(self, intent: dict) -> float:
        pos = self.position
        if not pos:
            return 0.0
        volume = intent.get("volume")
        if volume is not None and float(volume) > 0:
            return min(float(volume) / pos.units, 1.0)
        return min(max(float(intent.get("fraction", 0.5) or 0.0), 0.0), 1.0)

    def _check_brackets(self, bar: int) -> None:
        """Intrabar SL / TP / trailing-stop checks (SL first — conservative)."""
        pos = self.position
        if pos is None:
            return
        high = float(self.df["high"].iloc[bar])
        low = float(self.df["low"].iloc[bar])

        if pos.trail_pct is not None and pos.trail_pct > 0:
            if pos.side == "long":
                pos.trail_peak = max(pos.trail_peak, high)
                stop = pos.trail_peak * (1.0 - pos.trail_pct / 100.0)
                if low <= stop:
                    self._close(1.0, stop, bar, "trailing_stop")
                    return
            else:
                pos.trail_peak = min(pos.trail_peak, low)
                stop = pos.trail_peak * (1.0 + pos.trail_pct / 100.0)
                if high >= stop:
                    self._close(1.0, stop, bar, "trailing_stop")
                    return

        if pos.side == "long":
            if pos.sl is not None and low <= pos.sl:
                self._close(1.0, pos.sl, bar, "stop_loss")
                return
            if pos.tp is not None and high >= pos.tp:
                self._close(1.0, pos.tp, bar, "take_profit")
        else:
            if pos.sl is not None and high >= pos.sl:
                self._close(1.0, pos.sl, bar, "stop_loss")
                return
            if pos.tp is not None and low <= pos.tp:
                self._close(1.0, pos.tp, bar, "take_profit")

    def _check_limit(self, order: dict, bar: int) -> bool:
        """Try to fill a pending limit order on this bar."""
        intent = order["intent"]
        limit = float(order["limit_price"])
        o = float(self.df["open"].iloc[bar])
        h = float(self.df["high"].iloc[bar])
        low = float(self.df["low"].iloc[bar])
        action = intent["action"]
        if action == "buy" and low <= limit:
            fill = min(o, limit)          # gap through -> fill at open (better)
            self._fill_entry(action, fill, bar, intent)
            return True
        if action == "sell" and h >= limit:
            fill = max(o, limit)
            self._fill_entry(action, fill, bar, intent)
            return True
        return False

    def _fill_entry(self, action: str, price: float, bar: int, intent: dict) -> None:
        """Shared entry fill for market + limit paths (no slippage on limits)."""
        side = "long" if action == "buy" else "short"
        pos = self.position
        if pos is not None:
            if pos.side == side:
                if not self.allow_pyramiding:
                    return
                units = self._target_units(intent, price)
                if units > 0:
                    commission = self._commission(units * price)
                    if side == "long":
                        self.cash -= units * price + commission
                    else:
                        self.cash += units * price - commission
                    pos.add(units, price, commission)
                return
            self._close(1.0, price, bar, "reverse")
        units = self._target_units(intent, price)
        if units > 0:
            self._open(side, units, price, bar, intent)

    def run(self, strategy: Any) -> dict:
        intents = _intents_from(strategy, self.df)
        by_bar: dict[int, list[dict]] = {}
        for intent in intents:
            bar = intent.get("bar_index")
            if bar is None:
                bar = self.ts_index.get(str(intent.get("bar_ts", "")))
            if bar is None:
                continue
            by_bar.setdefault(int(bar), []).append(intent)

        n = len(self.df)
        for bar in range(n):
            # 1. market orders due this bar (signal at bar-latency-1)
            due, remaining = [], []
            for order in self.pending:
                if order["kind"] == "market":
                    (due if order["fill_bar"] == bar else remaining).append(order)
                else:
                    remaining.append(order)
            self.pending = remaining
            for order in due:
                self._market_fill(order, bar)

            # 2. limit orders resting from the previous bar onwards
            still = []
            for order in self.pending:
                if order["kind"] == "limit" and bar > order["signal_bar"] \
                        and self._check_limit(order, bar):
                    continue
                still.append(order)
            self.pending = still

            # 3. intrabar bracket checks (SL first)
            self._check_brackets(bar)

            # 4. queue this bar's signals (fill next bar open + latency)
            for intent in by_bar.get(bar, []):
                action = str(intent.get("action", "")).lower()
                if action not in ("buy", "sell", "close", "close_partial"):
                    continue
                if action in ("buy", "sell") and \
                        str(intent.get("order_type", "market")).lower() == "limit":
                    limit = intent.get("limit_price") or intent.get("price")
                    if limit is None:
                        continue
                    self.pending.append({"kind": "limit", "intent": intent,
                                         "limit_price": float(limit), "signal_bar": bar})
                    continue
                self.pending.append({"kind": "market", "intent": intent,
                                     "fill_bar": min(bar + 1 + self.latency_bars, n)})

            # 5. mark to market
            close = float(self.df["close"].iloc[bar])
            self.equity_curve.append(round(self.equity(close), 6))

        # close any residual position at the last close for accounting
        if self.position is not None and n > 0:
            self._close(1.0, float(self.df["close"].iloc[n - 1]), n - 1, "end_of_data")

        result = {
            "equity": self.equity_curve,
            "trades": self.trades,
            "metrics": metrics_mod.compute_metrics(
                self.equity_curve, self.trades, self.periods_per_year),
        }
        return result


def simulate(df: pd.DataFrame, strategy: Any, config: dict | None = None) -> dict:
    """Run an event-driven simulation (see module docstring for semantics)."""
    return EventSimulator(df, config).run(strategy)
