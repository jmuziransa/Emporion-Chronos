"""The optimizer (Plan §36.2) — grid search with a fragility radius.

A parameter set is only as good as its neighborhood: a peak that collapses
when a parameter moves one step is a fragile peak, and §36.2's answer is
to measure it. After the grid search, each dimension is probed around the
optimum: the fragility radius is how far the parameter can move before
the score degrades beyond the tolerance. Small radius = knife-edge =
reported as fragile, whatever its headline score.

The optimizer only ever scores BACKTESTS — simulated truth (§52), and it
is the callable the walk-forward engine hands the in-sample slice to
(§52.4: the optimizer never sees the out-of-sample months)."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from .backtest import Backtester, SimBar, StrategyFn

DEFAULT_TOLERANCE = 0.10   # §36.2: score may degrade at most 10%


@dataclass
class OptimizerResult:
    best_params: dict[str, float]
    best_score: float
    scores: list[dict[str, Any]] = field(default_factory=list)
    fragility: dict[str, float] = field(default_factory=dict)   # param -> radius in grid steps
    fragile: bool = False
    truth_label: str = "simulated"


class Optimizer:
    def __init__(self, backtester: Backtester | None = None,
                 tolerance: float = DEFAULT_TOLERANCE) -> None:
        self.bt = backtester or Backtester()
        self.tolerance = tolerance

    def optimize(self, bars: Sequence[SimBar],
                 strategy_factory: Callable[..., StrategyFn],
                 grid: dict[str, Sequence[float]],
                 score: Callable[[Any], float] | None = None) -> OptimizerResult:
        """Grid search over `grid`, scored by `score` (default: total
        return, drawdown-penalized). The factory receives the params as
        keyword arguments and returns a strategy callable."""
        scorer = score or self._default_score
        keys = list(grid)
        results: list[dict[str, Any]] = []
        for values in itertools.product(*[grid[k] for k in keys]):
            params = dict(zip(keys, values))
            strategy = strategy_factory(**params)
            run = self.bt.run(bars, strategy)
            results.append({"params": params, "score": scorer(run), "result": run})
        results.sort(key=lambda r: r["score"], reverse=True)

        best = results[0]
        out = OptimizerResult(best_params=best["params"], best_score=best["score"],
                              scores=[{"params": r["params"], "score": r["score"]}
                                      for r in results])

        # §36.2: the fragility radius — how far can each parameter move
        # (in grid steps around the optimum) before the score degrades past
        # the tolerance? The probe walks the grid in both directions.
        floor = best["score"] * (1.0 - self.tolerance) if best["score"] > 0 else best["score"]
        for key in keys:
            radius = self._radius(results, key, floor)
            out.fragility[key] = radius
            if radius < 1.0:
                out.fragile = True
        return out

    @staticmethod
    def _radius(results: list[dict[str, Any]], key: str, floor: float) -> float:
        """Radius in grid steps: 0 = even one step kills the score; > 1 =
        the neighborhood holds. Walk outward from the best param until the
        score falls below the floor."""
        best = results[0]
        ordered = [r["params"][key] for r in results if r["params"] == best["params"]]
        best_value = best["params"][key]
        # the grid's step for this dimension (from any neighboring candidate)
        values = sorted({r["params"][key] for r in results})
        idx = values.index(best_value)
        step_up = abs(values[idx + 1] - best_value) if idx + 1 < len(values) else abs(values[1] - values[0]) if len(values) > 1 else 1.0
        step_down = abs(best_value - values[idx - 1]) if idx > 0 else step_up

        # probe up
        up = 0
        v = best_value + step_up
        while any(abs(r["params"][key] - v) < 1e-12 and r["score"] >= floor for r in results):
            up += 1
            v += step_up
        # probe down
        down = 0
        v = best_value - step_down
        while any(abs(r["params"][key] - v) < 1e-12 and r["score"] >= floor for r in results):
            down += 1
            v -= step_down
        return float(min(up, down)) if (up or down) else 0.0

    @staticmethod
    def _default_score(run: Any) -> float:
        """Total return with the drawdown penalized 2:1 — a strategy that
        makes its money in a 40% drawdown does not outrank a calmer one."""
        ret = run.stats.get("total_return_pct", 0.0)
        dd = run.stats.get("max_drawdown_pct", 0.0)
        return ret - 2.0 * dd
