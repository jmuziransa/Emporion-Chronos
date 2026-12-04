"""Quant statistics library — spreads, cointegration, pairs signals, Hurst.

Everything is numpy/pandas — no statsmodels/scipy dependency.

Approximation note (documented per ARCHITECTURE-V3 §3.3): the ADF p-value
in `cointegration_test` is a **piecewise-linear interpolation of the classic
Dickey-Fuller critical-value table** (1%/5%/10% ⇒ -3.43/-2.86/-2.57), not a
MacKinnon distribution. It is accurate to ~±0.02 near the critical region,
which is enough for the flag `is_cointegrated` (p < 0.05 ⇔ adf < -2.86).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

__all__ = ["zscore", "half_life", "cointegration_test", "pairs_signals",
           "hurst_exponent"]

# Dickey-Fuller critical-value ladder (no trend, large n) -> approx p-value
_ADF_TABLE = [(-5.00, 0.001), (-4.00, 0.004), (-3.43, 0.010), (-3.12, 0.025),
              (-2.86, 0.050), (-2.57, 0.100), (-2.23, 0.200), (-1.85, 0.350),
              (-1.50, 0.500), (-1.00, 0.700), (-0.50, 0.850), (0.00, 0.950),
              (1.00, 0.990), (2.00, 0.999)]


def _series(values: Any) -> pd.Series:
    if isinstance(values, pd.Series):
        return values.astype(float)
    return pd.Series([float(v) for v in values])


def zscore(values: Any, window: int | None = None) -> pd.Series:
    """(x - mean) / std. With `window`: rolling z-score. A zero-variance
    series maps to all zeros (never NaN/inf)."""
    s = _series(values)
    if window:
        mean = s.rolling(max(int(window), 1), min_periods=2).mean()
        std = s.rolling(max(int(window), 1), min_periods=2).std()
        out = (s - mean) / std.replace(0.0, np.nan)
        return out.fillna(0.0)
    std = s.std()
    if std is None or std == 0 or np.isnan(std):
        return pd.Series(0.0, index=s.index)
    return (s - s.mean()) / std


def half_life(spread: Any) -> float | None:
    """OU half-life via an AR(1) regression: spread_t = a + b * spread_{t-1};
    half-life = -ln(2) / ln(b). None when b <= 0 or b >= 1 (not mean-reverting)."""
    s = _series(spread).dropna()
    if len(s) < 10:
        return None
    x = s.shift(1).iloc[1:].to_numpy()
    y = s.iloc[1:].to_numpy()
    x = np.vstack([np.ones_like(x), x]).T
    try:
        beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    except np.linalg.LinAlgError:
        return None
    b = float(beta[1])
    if b <= 0.0 or b >= 1.0:
        return None
    return -math.log(2.0) / math.log(b)


def _adf_approx_p(t_stat: float) -> float:
    """Piecewise-linear interpolation of the DF critical-value table."""
    t = float(t_stat)
    if t <= _ADF_TABLE[0][0]:
        return _ADF_TABLE[0][1]
    if t >= _ADF_TABLE[-1][0]:
        return _ADF_TABLE[-1][1]
    for (t0, p0), (t1, p1) in zip(_ADF_TABLE, _ADF_TABLE[1:]):
        if t0 <= t <= t1:
            frac = (t - t0) / (t1 - t0)
            return p0 + frac * (p1 - p0)
    return 0.5


def cointegration_test(y: Any, x: Any) -> dict:
    """Engle-Granger two-step cointegration test (manual implementation).

    Step 1: OLS y = alpha + beta*x (numpy least squares).
    Step 2: Dickey-Fuller t-stat on the residuals' AR(1) coefficient
            (Δe_t = ρ·e_{t-1} + u) with a hand-rolled standard error.
    The p-value is the documented table approximation (module docstring).
    Returns {"spread_beta", "alpha", "adf_stat", "approx_p",
             "is_cointegrated", "n"}.
    """
    ys = _series(y).dropna()
    xs = _series(x).dropna()
    if isinstance(y, pd.Series) and isinstance(x, pd.Series):
        idx = ys.index.intersection(xs.index)
        ys, xs = ys.loc[idx], xs.loc[idx]
    n = min(len(ys), len(xs))
    if n < 20:
        return {"spread_beta": 0.0, "alpha": 0.0, "adf_stat": 0.0, "approx_p": 1.0,
                "is_cointegrated": False, "n": int(n)}
    yv = ys.to_numpy()[-n:]
    xv = xs.to_numpy()[-n:]

    design = np.vstack([np.ones_like(xv), xv]).T
    (alpha, beta), *_ = np.linalg.lstsq(design, yv, rcond=None)
    resid = yv - design @ np.array([alpha, beta])

    e_prev = resid[:-1]
    d_e = np.diff(resid)
    X = np.vstack([np.ones_like(e_prev), e_prev]).T
    coef, *_ = np.linalg.lstsq(X, d_e, rcond=None)
    rho = float(coef[1])
    err = d_e - X @ coef
    dof = max(len(d_e) - 2, 1)
    s2 = float(err @ err) / dof
    xtx_inv = np.linalg.inv(X.T @ X)
    se = math.sqrt(max(s2 * float(xtx_inv[1, 1]), 1e-18))
    t_stat = rho / se
    approx_p = _adf_approx_p(t_stat)
    return {"spread_beta": round(float(beta), 6), "alpha": round(float(alpha), 6),
            "adf_stat": round(t_stat, 4), "approx_p": round(approx_p, 4),
            "is_cointegrated": bool(approx_p < 0.05), "n": int(n)}


def pairs_signals(spread: Any, window: int = 20, entry_z: float = 2.0,
                  exit_z: float = 0.5) -> list[dict]:
    """Z-score band signals for a spread series.

    Flat:   z >= +entry_z -> "enter_short_spread"; z <= -entry_z -> "enter_long_spread"
    In-position: |z| <= exit_z -> "exit"
    Returns [{"ts", "action", "z"}] (ts from the Series index, else the
    positional index).
    """
    s = _series(spread)
    if len(s) < max(window, 3):
        return []
    mean = s.rolling(window, min_periods=2).mean()
    std = s.rolling(window, min_periods=2).std().replace(0.0, np.nan)
    z = ((s - mean) / std).dropna()

    out: list[dict] = []
    state: str | None = None      # None | "long" | "short"
    for ts, value in z.items():
        zv = float(value)
        if np.isnan(zv):
            continue
        if state is None:
            if zv >= entry_z:
                state = "short"
                out.append({"ts": str(ts), "action": "enter_short_spread", "z": round(zv, 4)})
            elif zv <= -entry_z:
                state = "long"
                out.append({"ts": str(ts), "action": "enter_long_spread", "z": round(zv, 4)})
        else:
            if abs(zv) <= exit_z:
                out.append({"ts": str(ts), "action": "exit", "z": round(zv, 4)})
                state = None
    return out


def _al_expected_rs(n: int) -> float:
    """Anis-Lloyd expected R/S under an iid null for window size n
    (retained for reference/calibration use)."""
    if n < 2:
        return 1.0
    total = sum(math.sqrt((n - i) / i) for i in range(1, n))
    back = 1.0 / math.sqrt(n * math.pi / 2.0)
    if n <= 340:
        return ((n - 0.5) / n) * back * total
    return back * total


def _mean_rs(s: np.ndarray, w: int) -> float | None:
    """Mean rescaled range over non-overlapping chunks of size w."""
    rs_values: list[float] = []
    for start in range(0, len(s) - w + 1, w):
        chunk = s[start:start + w]
        dev = chunk - chunk.mean()
        cum = np.cumsum(dev)
        rng = float(np.max(cum) - np.min(cum))
        sd = float(np.std(chunk))
        if sd > 1e-12:
            rs_values.append(rng / sd)
    return float(np.mean(rs_values)) if rs_values else None


def hurst_exponent(series: Any, min_window: int = 8) -> float:
    """Simplified rescaled-range (R/S) Hurst exponent of the series as given.

    H quantifies the memory of the *values* of the series: iid noise scores
    H ≈ 0.5, persistent/trending series (positively autocorrelated spreads,
    momentum runs) score H > 0.5, mean-reverting/stationary series score
    H < 0.5.  (If you feed the price levels of an efficient market — an
    integrated random walk — expect H → 1; pass *returns* when you want the
    0.5 null for that data.)

    Small-sample bias is handled by calibrating against a deterministic
    iid-null baseline (a seeded standard-normal series of the same length
    scored on the same window grid): H = 0.5 + slope of
    log(R/S_observed / R/S_null) vs log(window). Returns 0.5 (random-walk
    prior) when the series is too short for two window sizes.
    """
    s = _series(series).dropna().to_numpy()
    if len(s) < min_window * 2:
        return 0.5
    sizes: list[int] = []
    w = min_window
    while w <= len(s) // 2:
        sizes.append(w)
        w *= 2
    if len(sizes) < 2:
        sizes = [max(4, len(s) // 4), max(8, len(s) // 2)]
        sizes = sorted({x for x in sizes if 4 <= x <= len(s)})
        if len(sizes) < 2:
            return 0.5

    null = np.random.RandomState(12345).standard_normal(len(s))
    log_ratio: list[float] = []
    log_ws: list[float] = []
    for size in sizes:
        rs = _mean_rs(s, size)
        rs_null = _mean_rs(null, size)
        if not rs or not rs_null or rs <= 0 or rs_null <= 0:
            continue
        log_ratio.append(math.log(rs / rs_null))
        log_ws.append(math.log(size))
    if len(log_ratio) < 2:
        return 0.5
    slope = float(np.polyfit(np.array(log_ws), np.array(log_ratio), 1)[0])
    return round(min(max(0.5 + slope, 0.0), 1.0), 4)
