"""vectorbt runner — optional vectorized backtest sweep backend.

When vectorbt is installed (Apache-2.0 + Commons Clause — internal use fine),
``sweep(candles_df, spec, grid)`` maps our strategy spec + parameter grid onto
``vbt.Portfolio.from_signals`` broadcasts and returns per-combo metrics.

Without vectorbt it raises ``AdapterUnavailable`` — the backtest engine's own
pure-pandas/numpy vectorized core is the always-available fallback (it must
work with zero optional deps; vectorbt only accelerates it).

Notes from the matrix: v1.2.2 needs py>=3.11, pulls vectorbt-rust wheels +
numba (first-call JIT warmup), memory-hungry on huge grids; PRO version is
the commercial successor (do not confuse).
"""
from __future__ import annotations

from typing import Any

from . import AdapterUnavailable

INSTALL_HINT = "pip install vectorbt"


def available() -> bool:
    try:
        import vectorbt  # noqa: F401, PLC0415
        return True
    except ImportError:
        return False


def sweep(candles_df, spec: dict, grid: dict[str, list]) -> list[dict[str, Any]]:
    """Run a vectorized parameter sweep.

    * ``candles_df`` — DataFrame with an (ascending) ``close`` column.
    * ``spec``       — ``{"kind": "cross", "fast": 10, "slow": 30}``
                       (sma cross) or builder-rule intents.
    * ``grid``       — ``{"fast": [5, 10, 15], "slow": [20, 30, 60]}``.

    Returns a list of per-combo metric dicts (``params`` + returns/sharpe/
    max_dd/trades), sorted best-first by total return.
    """
    try:
        import vectorbt as vbt  # noqa: PLC0415 — deliberate lazy import
        import numpy as np  # noqa: PLC0415 — installed with pandas stack
    except ImportError as exc:
        raise AdapterUnavailable(
            f"vectorbt not installed — {INSTALL_HINT} (the built-in pure-pandas "
            "backtest core works without it)") from exc

    if candles_df is None or len(candles_df) == 0:
        return []

    close = candles_df["close"]
    fast_keys = grid.get("fast", [spec.get("fast", 10)])
    slow_keys = grid.get("slow", [spec.get("slow", 30)])
    init_cash = float(spec.get("capital", 100_000.0))
    fees = float(spec.get("commission", 0.0))

    results: list[dict[str, Any]] = []
    for fast in fast_keys:
        for slow in slow_keys:
            if int(fast) >= int(slow):
                continue
            fast_ma = close.rolling(int(fast)).mean()
            slow_ma = close.rolling(int(slow)).mean()
            entries = fast_ma > slow_ma
            exits = fast_ma < slow_ma
            pf = vbt.Portfolio.from_signals(
                close, entries, exits, init_cash=init_cash, fees=fees,
                direction="longonly", freq="1h",
            )
            total = float(pf.total_return())
            dd = float(pf.max_drawdown())
            trades = int(pf.trades.count()) if hasattr(pf, "trades") else 0
            sharpe = float(pf.sharpe_ratio()) if hasattr(pf, "sharpe_ratio") else 0.0
            results.append({
                "params": {"fast": int(fast), "slow": int(slow)},
                "total_return": round(total, 6),
                "sharpe": round(sharpe, 4) if np.isfinite(sharpe) else 0.0,
                "max_drawdown": round(dd, 6),
                "trades": trades,
            })
    results.sort(key=lambda r: r["total_return"], reverse=True)
    return results
