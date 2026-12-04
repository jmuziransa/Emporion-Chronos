"""Backtest robustness toolkit — walk-forward, Monte Carlo, overfit checks.

  * walk_forward(df, spec, segments)  — split the series into contiguous
    segments and report per-segment metrics (stability of edge).
  * monte_carlo(trades, n, seed)      — bootstrap trade order (with
    replacement), compound the pnl_pct path, report total-return percentiles
    and the 5th percentile of max drawdown. Deterministic via random.Random.
  * out_of_sample(metrics_in, metrics_oos) — degradation report between the
    in-sample and out-of-sample metric blocks.
  * overfit_score(in_sharpe, oos_sharpe) — heuristic 0..1 (1 = the in-sample
    edge completely failed out of sample; 0 = held or improved).
"""
from __future__ import annotations

import random
from typing import Any

import numpy as np
import pandas as pd

from . import vectorized as vectorized_mod

__all__ = ["walk_forward", "monte_carlo", "out_of_sample", "overfit_score"]


# ------------------------------------------------------------------ walk-forward


def walk_forward(df: pd.DataFrame, spec: dict, segments: int = 4,
                 config: dict | None = None, params: dict | None = None) -> dict:
    """Per-segment metrics for one strategy spec over contiguous splits."""
    segments = max(int(segments or 4), 2)
    n = len(df)
    if n < segments * 8:
        return {"segments": [], "error": "not enough bars for the requested segments"}
    bounds = np.linspace(0, n, segments + 1, dtype=int)
    ts = df["ts"].astype(str) if "ts" in df.columns else None
    out: list[dict] = []
    for i in range(segments):
        chunk = df.iloc[bounds[i]:bounds[i + 1]].reset_index(drop=True)
        if len(chunk) < 4:
            continue
        try:
            res = vectorized_mod.run_one(chunk, spec, params, config)
            seg_metrics = res["metrics"]
        except Exception as exc:  # noqa: BLE001 — a broken segment is reported, not raised
            seg_metrics = {"error": f"{type(exc).__name__}: {exc}"}
        out.append({
            "segment": i,
            "from": str(ts.iloc[bounds[i]]) if ts is not None else int(bounds[i]),
            "to": str(ts.iloc[bounds[i + 1] - 1]) if ts is not None else int(bounds[i + 1] - 1),
            "n_bars": int(bounds[i + 1] - bounds[i]),
            "metrics": seg_metrics,
        })
    sharpes = [s["metrics"].get("sharpe", 0.0) for s in out
               if isinstance(s["metrics"], dict) and "sharpe" in s["metrics"]]
    summary = {
        "segments": len(out),
        "mean_sharpe": round(float(np.mean(sharpes)), 4) if sharpes else 0.0,
        "positive_segments": sum(1 for s in sharpes if s > 0),
    }
    return {"segments": out, "summary": summary}


# ------------------------------------------------------------------ monte carlo


def _percentile(sorted_values: list[float], p: float) -> float:
    """Linear-interpolation percentile on a pre-sorted list."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * max(min(p, 100.0), 0.0) / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_values) - 1)
    frac = k - lo
    return sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac


def monte_carlo(trades: list[dict], n: int = 1000, seed: int = 42,
                start_equity: float = 100.0) -> dict:
    """Bootstrap the trade order n times (with replacement).

    Each resample compounds the trade pnl_pct chain from `start_equity`;
    returns percentiles of the total return plus the 5th percentile of the
    max drawdown distribution. Deterministic for a fixed seed.
    """
    pnls = [float(t.get("pnl_pct", 0.0) or 0.0) for t in (trades or [])]
    if not pnls:
        return {"p5": 0.0, "p50": 0.0, "p95": 0.0, "max_dd_p5": 0.0,
                "n_trades": 0, "n_runs": 0, "mean_final": 0.0}
    rng = random.Random(seed)
    n = max(int(n or 1000), 1)
    finals: list[float] = []
    max_dds: list[float] = []
    count = len(pnls)
    for _ in range(n):
        eq, peak, mdd = start_equity, start_equity, 0.0
        for _ in range(count):
            eq *= 1.0 + rng.choice(pnls) / 100.0
            peak = max(peak, eq)
            if peak > 0:
                mdd = max(mdd, (peak - eq) / peak * 100.0)
        finals.append((eq / start_equity - 1.0) * 100.0)
        max_dds.append(mdd)
    finals_sorted = sorted(finals)
    dds_sorted = sorted(max_dds)
    return {
        "p5": round(_percentile(finals_sorted, 5), 4),
        "p50": round(_percentile(finals_sorted, 50), 4),
        "p95": round(_percentile(finals_sorted, 95), 4),
        "max_dd_p5": round(_percentile(dds_sorted, 5), 4),
        "max_dd_p50": round(_percentile(dds_sorted, 50), 4),
        "n_trades": count,
        "n_runs": n,
        "mean_final": round(float(np.mean(finals)), 4),
        "seed": seed,
    }


# ------------------------------------------------------------------ OOS / overfit


_OOS_KEYS = ("total_return_pct", "sharpe", "max_drawdown_pct", "win_rate",
             "profit_factor", "trades_count")


def out_of_sample(metrics_in: dict, metrics_oos: dict) -> dict:
    """Side-by-side in-sample vs out-of-sample report + degradation deltas."""
    metrics_in = metrics_in or {}
    metrics_oos = metrics_oos or {}

    def pick(block: dict) -> dict:
        return {k: block.get(k, 0.0) for k in _OOS_KEYS}

    ins, oos = pick(metrics_in), pick(metrics_oos)
    degradation: dict[str, float] = {}
    for key in _OOS_KEYS:
        a, b = float(ins[key] or 0.0), float(oos[key] or 0.0)
        if abs(a) < 1e-12:
            degradation[key] = 0.0
        else:
            degradation[key] = round((b - a) / abs(a) * 100.0, 4)
    return {
        "in_sample": ins,
        "out_of_sample": oos,
        "degradation_pct": degradation,
        "overfit_score": overfit_score(ins.get("sharpe", 0.0), oos.get("sharpe", 0.0)),
    }


def overfit_score(in_sample_sharpe: float, oos_sharpe: float) -> float:
    """Heuristic 0..1: how much of the in-sample Sharpe failed out of sample.

    0   -> out-of-sample Sharpe held (or improved / no in-sample edge)
    1   -> the edge fully inverted (or vanished while in-sample was positive)
    """
    ins = float(in_sample_sharpe or 0.0)
    oos = float(oos_sharpe or 0.0)
    if ins <= 0:
        return 0.0
    score = (ins - oos) / (abs(ins) + 1e-9)
    return min(max(score, 0.0), 1.0)
