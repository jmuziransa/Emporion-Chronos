"""Vectorized backtests — pure pandas/numpy parameter sweeps.

No vectorbt dependency: the whole sweep runs on numpy position series
(vectorbt-inspired semantics — if vectorbt is ever installed the results
stay identical because we never import it; the code path below is the
implementation, not a fallback).

Strategy specs:
  * {"kind": "cross", "fast": "sma", "slow": "sma"}   — MA cross, long/flat.
    Params: {"fast": <period>, "slow": <period>} (defaults 10 / 50).
  * {"kind": "builder", "config": {...}}              — lab rule DSL config;
    "{param}" placeholders in the config are substituted from the sweep
    params (e.g. "sma_{fast}").
  * {"kind": "code", "code": "..."}                   — sandboxed python
    strategy (slow — intended for single runs, not big grids).

Position semantics: the signal generated at the close of bar t is held from
bar t+1 (pos.shift(1)); turnover pays the configured cost in bps per unit
traded. Trades are reconstructed from position changes; trade pnl equals the
equity delta over the holding window so metrics stay consistent with the
equity curve.
"""
from __future__ import annotations

import itertools
from typing import Any

import numpy as np
import pandas as pd

from ..lab import builder as builder_mod
from ..lab import sandbox as sandbox_mod
from . import metrics as metrics_mod

__all__ = ["run_one", "sweep", "positions_from_spec"]


# ------------------------------------------------------------------ strategies


def _substitute(obj: Any, params: dict) -> Any:
    """Deep-replace "{key}" placeholders in a spec config with sweep params."""
    if isinstance(obj, str):
        out = obj
        for key, value in params.items():
            out = out.replace("{" + str(key) + "}", str(value))
        return out
    if isinstance(obj, dict):
        return {k: _substitute(v, params) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_substitute(v, params) for v in obj]
    return obj


def positions_from_spec(df: pd.DataFrame, spec: dict, params: dict | None = None) -> pd.Series:
    """Target position per bar: +1 long, -1 short, 0 flat (signal at close)."""
    spec = spec or {}
    kind = str(spec.get("kind", "builder")).lower()
    params = dict(params or {})
    close = df["close"].astype(float)

    if kind == "cross":
        fast_type = str(spec.get("fast", "sma")).lower()
        slow_type = str(spec.get("slow", "sma")).lower()
        fast_p = int(params.get("fast", spec.get("fast_period", 10)))
        slow_p = int(params.get("slow", spec.get("slow_period", 50)))
        fast = (builder_mod.sma(close, fast_p) if fast_type == "sma"
                else builder_mod.ema(close, fast_p))
        slow = (builder_mod.sma(close, slow_p) if slow_type == "sma"
                else builder_mod.ema(close, slow_p))
        above = (fast > slow).astype(int)
        below = (fast < slow).astype(int)
        long_only = bool(spec.get("long_only", True))
        raw = above if long_only else above - below
        # warmup: no position before the slow MA exists
        raw = raw.where(slow.notna() & slow.shift(slow_p).notna(), 0)
        return raw

    if kind == "builder":
        config = _substitute(spec.get("config") or {}, params)
        intents = builder_mod.evaluate(config, df)
        pos = np.zeros(len(df), dtype=float)
        ts_index = {str(t): i for i, t in enumerate(
            df["ts"].astype(str) if "ts" in df.columns else
            pd.Series([str(i) for i in range(len(df))]))}
        current = 0.0
        by_bar: dict[int, list[str]] = {}
        for intent in intents:
            bar = intent.get("bar_index")
            if bar is None:
                bar = ts_index.get(str(intent.get("bar_ts", "")))
            if bar is not None:
                by_bar.setdefault(int(bar), []).append(str(intent.get("action", "")))
        for bar in range(len(df)):
            for action in by_bar.get(bar, []):
                if action == "buy":
                    current = 1.0
                elif action == "sell":
                    current = -1.0
                elif action in ("close", "close_partial"):
                    current = 0.0 if action == "close" else current * 0.5
            pos[bar] = current
        return pd.Series(pos, index=df.index)

    if kind == "code":
        res = sandbox_mod.run_code_strategy(spec.get("code") or "", df)
        intents = res.get("intents") or [] if res.get("ok") else []
        pos = np.zeros(len(df), dtype=float)
        current = 0.0
        for intent in intents:       # sandbox intents are "now" decisions
            action = str(intent.get("action", ""))
            if action == "buy":
                current = 1.0
            elif action == "sell":
                current = -1.0
            elif action == "close":
                current = 0.0
        if len(df):
            pos[-1] = current
        return pd.Series(pos, index=df.index)

    raise ValueError(f"unknown strategy spec kind: {kind!r}")


# ------------------------------------------------------------------ accounting


def _pnl_from_positions(df: pd.DataFrame, pos: pd.Series, config: dict) -> dict:
    """Equity curve + trade list from a target-position series."""
    cfg = dict(config or {})
    capital = float(cfg.get("capital", 100_000.0))
    cost_bps = (float(cfg.get("spread_bps", 0.0)) + float(cfg.get("commission_bps", 0.0))
                + float(cfg.get("slippage_bps", 0.0)))
    ppy = int(cfg.get("periods_per_year", 365))

    close = df["close"].astype(float).to_numpy()
    rets = np.zeros(len(close), dtype=float)
    rets[1:] = close[1:] / close[:-1] - 1.0
    eff = pos.shift(1).fillna(0.0).to_numpy()          # held during bar t
    turnover = np.abs(np.diff(np.concatenate(([0.0], eff))))
    strat_rets = eff * rets - turnover * cost_bps / 10_000.0
    equity = capital * np.cumprod(1.0 + strat_rets)
    equity_list = [round(float(capital), 6)] + [round(float(e), 6) for e in equity]

    # ---- reconstruct trades from position segments ----
    trades: list[dict] = []
    i = 0
    n = len(eff)
    while i < n:
        if eff[i] == 0:
            i += 1
            continue
        side = eff[i]
        j = i
        while j < n and eff[j] == side:
            j += 1
        entry_idx, exit_idx = max(i - 1, 0), max(j - 1, 0)
        entry_price = close[entry_idx]
        exit_price = close[exit_idx]
        direction = 1.0 if side > 0 else -1.0
        pnl_pct = direction * (exit_price / entry_price - 1.0) * 100.0 \
            if entry_price > 0 else 0.0
        eq_in = equity_list[entry_idx] if entry_idx < len(equity_list) else capital
        eq_out = equity_list[exit_idx + 1] if exit_idx + 1 < len(equity_list) else eq_in
        trades.append({
            "id": f"v{len(trades) + 1}",
            "symbol": str(cfg.get("symbol", "BACKTEST")),
            "side": "long" if side > 0 else "short",
            "size": round(abs(eq_in * float(cfg.get("size_pct", 100)) / 100.0
                              / entry_price), 8) if entry_price > 0 else 0.0,
            "entry_price": round(float(entry_price), 8),
            "exit_price": round(float(exit_price), 8),
            "entry_ts": str(df["ts"].iloc[entry_idx]) if "ts" in df.columns else str(entry_idx),
            "exit_ts": str(df["ts"].iloc[exit_idx]) if "ts" in df.columns else str(exit_idx),
            "bars_held": max(j - i, 1),
            "pnl": round(float(eq_out - eq_in), 6),
            "pnl_pct": round(float(pnl_pct), 6),
            "reason": "vectorized",
        })
        i = j
    return {"equity": equity_list, "trades": trades,
            "metrics": metrics_mod.compute_metrics(equity_list, trades, ppy)}


# ------------------------------------------------------------------ public API


def run_one(df: pd.DataFrame, spec: dict, params: dict | None = None,
            config: dict | None = None) -> dict:
    """One parameter combination -> {"params", "metrics", "equity", "trades"}."""
    pos = positions_from_spec(df, spec, params)
    out = _pnl_from_positions(df, pos, config)
    out["params"] = dict(params or {})
    return out


def sweep(df: pd.DataFrame, spec: dict, param_grid: dict | None = None,
          config: dict | None = None) -> list[dict]:
    """Evaluate every parameter combination, sorted by Sharpe (desc).

    Returns [{"params": {...}, "metrics": {...}}, ...]. An empty grid runs
    the spec once with its default parameters.
    """
    grid = {str(k): list(v) for k, v in (param_grid or {}).items() if v}
    if not grid:
        res = run_one(df, spec, {}, config)
        return [{"params": res["params"], "metrics": res["metrics"]}]
    keys = sorted(grid)
    results = []
    for combo in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, combo))
        res = run_one(df, spec, params, config)
        results.append({"params": params, "metrics": res["metrics"]})
    results.sort(key=lambda r: r["metrics"].get("sharpe", 0.0) or 0.0, reverse=True)
    return results
