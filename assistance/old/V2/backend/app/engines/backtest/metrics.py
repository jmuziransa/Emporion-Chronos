"""Backtest performance metrics — pure python/numpy, no TA libs.

Everything is computed from two artefacts a simulation produces:
  * equity  — list[float] mark-to-market values per bar (equity[0] = capital)
  * trades  — list[dict] closed-trade records with at least:
              {"pnl": float, "pnl_pct": float, "bars_held": int, ...}

Annualisation uses the 24/7 calendar convention (crypto-friendly):
  1m: 525600  5m: 105120  15m: 35040  1h: 8760  4h: 2190  1d: 365
Use `periods_per_year(timeframe)` to translate a timeframe string.

All outputs are JSON-safe floats rounded to 6 decimals; undefined ratios
(zero denominators) are returned as 0.0 and documented per function.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

__all__ = ["compute_metrics", "periods_per_year", "TIMEFRAME_PPY"]

TIMEFRAME_PPY = {"1m": 525600, "5m": 105120, "15m": 35040,
                 "1h": 8760, "4h": 2190, "1d": 365}


def periods_per_year(timeframe: str) -> int:
    """Bars per year for a timeframe string (24/7 calendar convention)."""
    return TIMEFRAME_PPY.get(str(timeframe).lower(), 8760)


def _r(value: Any, digits: int = 6) -> float:
    try:
        out = round(float(value), digits)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(out) or math.isinf(out):
        return 0.0
    return out


def _returns(equity: list[float]) -> np.ndarray:
    eq = np.asarray([float(e) for e in equity], dtype=float)
    if len(eq) < 2 or eq[0] <= 0:
        return np.array([])
    return eq[1:] / eq[:-1] - 1.0


def total_return_pct(equity: list[float]) -> float:
    """(equity[-1] / equity[0] - 1) * 100."""
    if len(equity) < 2 or not equity[0]:
        return 0.0
    return (float(equity[-1]) / float(equity[0]) - 1.0) * 100.0


def cagr(equity: list[float], ppy: int = 365) -> float:
    """Compound annual growth rate in percent (0.0 when not computable)."""
    if len(equity) < 2 or equity[0] <= 0 or equity[-1] <= 0:
        return 0.0
    years = (len(equity) - 1) / float(max(ppy, 1))
    if years <= 0:
        return 0.0
    try:
        return ((float(equity[-1]) / float(equity[0])) ** (1.0 / years) - 1.0) * 100.0
    except (ZeroDivisionError, OverflowError, ValueError):
        return 0.0


def sharpe(equity: list[float], ppy: int = 365, rf: float = 0.0) -> float:
    """Annualised Sharpe ratio, rf = 0, population std of per-bar returns."""
    rets = _returns(equity)
    if rets.size < 2:
        return 0.0
    excess = rets - rf / max(ppy, 1)
    std = float(np.std(excess))
    if std <= 0:
        return 0.0
    return float(np.mean(excess)) / std * math.sqrt(ppy)


def sortino(equity: list[float], ppy: int = 365, rf: float = 0.0) -> float:
    """Annualised Sortino ratio. 0.0 when there is no downside deviation
    (monotonically increasing equity) — documented convention."""
    rets = _returns(equity)
    if rets.size < 2:
        return 0.0
    excess = rets - rf / max(ppy, 1)
    downside = np.minimum(excess, 0.0)
    dd = float(np.sqrt(np.mean(downside ** 2)))
    if dd <= 0:
        return 0.0
    return float(np.mean(excess)) / dd * math.sqrt(ppy)


def max_drawdown_pct(equity: list[float]) -> float:
    """Largest peak-to-trough decline, in percent of the peak."""
    eq = np.asarray([float(e) for e in equity], dtype=float)
    if eq.size < 2:
        return 0.0
    peaks = np.maximum.accumulate(eq)
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = (peaks - eq) / np.where(peaks > 0, peaks, np.nan)
    dd = np.nan_to_num(dd, nan=0.0, posinf=0.0, neginf=0.0)
    return float(np.max(dd)) * 100.0


def calmar(equity: list[float], ppy: int = 365) -> float:
    """CAGR / max drawdown (both as fractions). 0.0 when no drawdown."""
    mdd = max_drawdown_pct(equity)
    if mdd <= 0:
        return 0.0
    return cagr(equity, ppy) / mdd


def profit_factor(trades: list[dict]) -> float:
    """Gross profit / gross loss. When there are no losing trades the gross
    profit is returned (capped proxy for +infinity, JSON-safe)."""
    gains = losses = 0.0
    for t in trades:
        pnl = float(t.get("pnl", 0.0) or 0.0)
        if pnl > 0:
            gains += pnl
        elif pnl < 0:
            losses -= pnl
    if losses > 0:
        return gains / losses
    return gains


def win_rate(trades: list[dict]) -> float:
    """Percent of trades with pnl > 0."""
    if not trades:
        return 0.0
    wins = sum(1 for t in trades if float(t.get("pnl", 0.0) or 0.0) > 0)
    return wins / len(trades) * 100.0


def expectancy(trades: list[dict]) -> float:
    """Mean pnl per trade (account currency)."""
    if not trades:
        return 0.0
    return float(np.mean([float(t.get("pnl", 0.0) or 0.0) for t in trades]))


def exposure_pct(equity: list[float], trades: list[dict]) -> float:
    """Percent of bars with capital at risk, from sum(trade bars_held) /
    total bars. Overlapping trades cap at 100%."""
    total_bars = max(len(equity) - 1, 1)
    held = sum(int(t.get("bars_held", 0) or 0) for t in trades)
    return min(held / total_bars, 1.0) * 100.0


def recovery_factor(equity: list[float]) -> float:
    """|total return| / max drawdown (both percent). 0.0 when no drawdown."""
    mdd = max_drawdown_pct(equity)
    if mdd <= 0:
        return 0.0
    return abs(total_return_pct(equity)) / mdd


def compute_metrics(equity: list[float], trades: list[dict],
                    periods_per_year: int = 365) -> dict:
    """The full metric block from an equity curve + trade list.

    Keys: total_return_pct, cagr, sharpe, sortino, max_drawdown_pct, calmar,
    profit_factor, win_rate, expectancy, exposure_pct, trades_count,
    avg_trade_pct, best_trade_pct, worst_trade_pct, recovery_factor,
    final_equity.
    """
    equity = [float(e) for e in (equity or [])]
    trades = list(trades or [])
    ppy = max(int(periods_per_year or 1), 1)
    if len(equity) < 2:
        return {"total_return_pct": 0.0, "cagr": 0.0, "sharpe": 0.0, "sortino": 0.0,
                "max_drawdown_pct": 0.0, "calmar": 0.0, "profit_factor": 0.0,
                "win_rate": 0.0, "expectancy": 0.0, "exposure_pct": 0.0,
                "trades_count": len(trades), "avg_trade_pct": 0.0,
                "best_trade_pct": 0.0, "worst_trade_pct": 0.0,
                "recovery_factor": 0.0, "final_equity": equity[0] if equity else 0.0}

    pnls_pct = [float(t.get("pnl_pct", 0.0) or 0.0) for t in trades]
    return {
        "total_return_pct": _r(total_return_pct(equity), 4),
        "cagr": _r(cagr(equity, ppy), 4),
        "sharpe": _r(sharpe(equity, ppy), 4),
        "sortino": _r(sortino(equity, ppy), 4),
        "max_drawdown_pct": _r(max_drawdown_pct(equity), 4),
        "calmar": _r(calmar(equity, ppy), 4),
        "profit_factor": _r(profit_factor(trades), 4),
        "win_rate": _r(win_rate(trades), 4),
        "expectancy": _r(expectancy(trades), 4),
        "exposure_pct": _r(exposure_pct(equity, trades), 4),
        "trades_count": len(trades),
        "avg_trade_pct": _r(float(np.mean(pnls_pct)) if pnls_pct else 0.0, 4),
        "best_trade_pct": _r(max(pnls_pct) if pnls_pct else 0.0, 4),
        "worst_trade_pct": _r(min(pnls_pct) if pnls_pct else 0.0, 4),
        "recovery_factor": _r(recovery_factor(equity), 4),
        "final_equity": _r(equity[-1], 2),
    }
