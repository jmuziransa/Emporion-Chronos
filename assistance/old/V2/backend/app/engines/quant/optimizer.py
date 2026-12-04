"""Quant optimizer — grid + random search over a strategy spec.

`optimize(df, spec, grid, n_iter, objective)` evaluates every combination of
`grid` (or a seeded random sample when `n_iter` is given) through the
backtest engine's vectorized core and ranks them by the requested objective
metric ("sharpe" by default; any metrics.py key works — bigger is better).
"""
from __future__ import annotations

import itertools
import random
from typing import Any

import pandas as pd

from ..backtest import vectorized as vectorized_mod

__all__ = ["optimize", "OBJECTIVES"]

OBJECTIVES = ("sharpe", "total_return_pct", "calmar", "profit_factor",
              "sortino", "recovery_factor")
RANDOM_SEED = 42


def _objective_key(objective: str) -> str:
    key = str(objective or "sharpe")
    return key if key in OBJECTIVES else "sharpe"


def optimize(df: pd.DataFrame, spec: dict, grid: dict[str, list],
             n_iter: int | None = None, objective: str = "sharpe",
             config: dict | None = None) -> dict:
    """Grid / random search. Returns {"results": [...], "best": {...} | None,
    "objective", "n_combos", "sampled": bool} with results sorted by the
    objective (desc)."""
    key = _objective_key(objective)
    grid = {str(k): list(v) for k, v in (grid or {}).items() if v}
    if not grid:
        res = vectorized_mod.run_one(df, spec or {}, {}, config)
        results = [{"params": {}, "metrics": res["metrics"]}]
        return {"results": results, "best": results[0], "objective": key,
                "n_combos": 1, "sampled": False}

    keys = sorted(grid)
    combos = [dict(zip(keys, values)) for values in itertools.product(*(grid[k] for k in keys))]
    sampled = False
    if n_iter is not None and 0 < int(n_iter) < len(combos):
        combos = random.Random(RANDOM_SEED).sample(combos, int(n_iter))
        sampled = True

    results: list[dict] = []
    for params in combos:
        try:
            res = vectorized_mod.run_one(df, spec, params, config)
            results.append({"params": params, "metrics": res["metrics"]})
        except Exception:  # noqa: BLE001 — a broken combo is skipped, not fatal
            continue
    results.sort(key=lambda r: (r["metrics"].get(key, 0.0) or 0.0), reverse=True)
    best = results[0] if results else None
    return {"results": results, "best": best, "objective": key,
            "n_combos": len(combos), "sampled": sampled}
