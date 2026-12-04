"""Quant factors — momentum, reversal, volatility, volume, seasonality.

All factors take a candle DataFrame (ts, open, high, low, close, volume) and
return a float Series aligned with it (NaN during warmup). Factor catalogue:

  momentum_3 / momentum_6 / momentum_12 — close.pct_change(N)
  reversal_5                            — NEGATIVE z-scored 5-bar return
                                           (high value = oversold = bullish)
  volatility_20                         — rolling 20-bar std of 1-bar returns
  volume_20                             — volume / rolling-20 mean volume - 1
  seasonal_dow                          — day-of-week index (0=Mon .. 6=Sun)

`factor_ic` computes the cross-sectional rank IC (Spearman per date across
assets): factor_df and fwd_returns_df share an index of dates and one column
per asset. `quantile_returns` buckets a factor against realised returns.
"""
from __future__ import annotations

from typing import Any, Iterable

import numpy as np
import pandas as pd

__all__ = ["momentum", "momentum_3", "momentum_6", "momentum_12", "reversal_5",
           "volatility_20", "volume_20", "seasonal_dow", "FACTOR_FUNCS",
           "compute_factors", "forward_returns", "factor_ic", "quantile_returns",
           "ts_ic"]


# ------------------------------------------------------------------ factors


def _close(df: pd.DataFrame) -> pd.Series:
    return df["close"].astype(float)


def momentum(df: pd.DataFrame, period: int) -> pd.Series:
    """N-bar momentum: close / close[N ago] - 1."""
    return _close(df).pct_change(max(int(period), 1))


def momentum_3(df: pd.DataFrame) -> pd.Series:
    return momentum(df, 3)


def momentum_6(df: pd.DataFrame) -> pd.Series:
    return momentum(df, 6)


def momentum_12(df: pd.DataFrame) -> pd.Series:
    return momentum(df, 12)


def reversal_5(df: pd.DataFrame) -> pd.Series:
    """Mean-reversion factor: negative z-score of the 5-bar return."""
    ret5 = _close(df).pct_change(5)
    std = ret5.std()
    z = (ret5 - ret5.mean()) / std if std and std > 0 else ret5 * 0.0
    return -z


def volatility_20(df: pd.DataFrame) -> pd.Series:
    """Rolling 20-bar standard deviation of 1-bar returns."""
    return _close(df).pct_change().rolling(20, min_periods=5).std()


def volume_20(df: pd.DataFrame) -> pd.Series:
    """Volume ratio vs its 20-bar mean."""
    vol = df["volume"].astype(float)
    mean = vol.rolling(20, min_periods=5).mean()
    out = vol / mean - 1.0
    return out.mask(mean <= 0, 0.0)


def seasonal_dow(df: pd.DataFrame) -> pd.Series:
    """Day-of-week index (0=Mon..6=Sun) as a numeric factor."""
    if "ts" not in df.columns:
        return pd.Series(np.nan, index=df.index)
    ts = pd.to_datetime(df["ts"], errors="coerce", utc=True)
    return ts.dt.weekday.astype(float).where(ts.notna())


FACTOR_FUNCS = {
    "momentum_3": momentum_3,
    "momentum_6": momentum_6,
    "momentum_12": momentum_12,
    "reversal_5": reversal_5,
    "volatility_20": volatility_20,
    "volume_20": volume_20,
    "seasonal_dow": seasonal_dow,
}


def compute_factors(df: pd.DataFrame, names: Iterable[str] | None = None) -> pd.DataFrame:
    """Factor matrix (one column per factor) from a candle DataFrame."""
    names = list(names) if names else list(FACTOR_FUNCS)
    out = {}
    for name in names:
        fn = FACTOR_FUNCS.get(str(name))
        out[name] = fn(df) if fn else pd.Series(np.nan, index=df.index)
    return pd.DataFrame(out, index=df.index)


def forward_returns(df: pd.DataFrame, horizon: int = 1) -> pd.Series:
    """Forward N-bar return (what a factor at bar t should predict)."""
    horizon = max(int(horizon), 1)
    close = _close(df)
    return close.shift(-horizon) / close - 1.0


# ------------------------------------------------------------------ IC


def _frame(values: Any) -> pd.DataFrame:
    if isinstance(values, pd.DataFrame):
        return values
    if isinstance(values, dict):
        return pd.DataFrame(values)
    return pd.DataFrame(values)


def factor_ic(factor_df: Any, fwd_returns_df: Any) -> dict:
    """Cross-sectional rank IC (Spearman) per date.

    Both frames: index = dates, columns = assets. Returns
    {"ic_mean", "ic_std", "ic_tstat", "ic_series": [{"ts", "ic"}], "n_periods"}.
    Dates with fewer than 3 valid asset pairs are skipped.
    """
    f = _frame(factor_df).astype(float)
    r = _frame(fwd_returns_df).astype(float)
    idx = f.index.intersection(r.index)
    cols = [c for c in f.columns if c in r.columns]
    if len(idx) < 2 or not cols:
        return {"ic_mean": 0.0, "ic_std": 0.0, "ic_tstat": 0.0, "ic_series": [],
                "n_periods": 0}

    ic_series: list[dict] = []
    for ts in idx:
        fv = f.loc[ts, cols].astype(float)
        rv = r.loc[ts, cols].astype(float)
        mask = fv.notna() & rv.notna()
        if int(mask.sum()) < 3:
            continue
        ic = pd.Series(fv[mask].values).corr(pd.Series(rv[mask].values),
                                             method="spearman")
        if ic is None or np.isnan(ic):
            continue
        ic_series.append({"ts": str(ts), "ic": round(float(ic), 6)})

    ics = np.array([p["ic"] for p in ic_series], dtype=float)
    n = ics.size
    if n == 0:
        return {"ic_mean": 0.0, "ic_std": 0.0, "ic_tstat": 0.0, "ic_series": [],
                "n_periods": 0}
    ic_mean = float(np.mean(ics))
    ic_std = float(np.std(ics))
    ic_tstat = ic_mean / (ic_std / np.sqrt(n)) if ic_std > 0 else 0.0
    return {"ic_mean": round(ic_mean, 6), "ic_std": round(ic_std, 6),
            "ic_tstat": round(float(ic_tstat), 6),
            "ic_series": ic_series, "n_periods": n}


def ts_ic(factor_df: Any, fwd_returns: Any) -> dict:
    """Time-series rank IC per factor column (single-asset studies):
    {"<factor>": spearman corr between the factor and the forward return}."""
    f = _frame(factor_df).astype(float)
    r = (fwd_returns.astype(float) if isinstance(fwd_returns, pd.Series)
         else _frame(fwd_returns).iloc[:, 0] if isinstance(fwd_returns, pd.DataFrame)
         and not _frame(fwd_returns).empty else None)
    if r is None:
        return {}
    out: dict[str, float] = {}
    for col in f.columns:
        pair = f[col].notna() & r.notna()
        if int(pair.sum()) < 5:
            continue
        corr = f[col][pair].corr(r[pair], method="spearman")
        if corr is not None and not np.isnan(corr):
            out[str(col)] = round(float(corr), 6)
    return out


# ------------------------------------------------------------------ quantiles


def quantile_returns(factor_series: Any, returns_series: Any, q: int = 5) -> dict:
    """Mean forward return per factor quantile: {"q1": .., "q2": .., ...}.

    Observations are sorted by factor value and split into `q` nearly-equal
    groups (np.array_split), so ties never break the bucketing.
    """
    f = pd.Series(factor_series).astype(float) if not isinstance(
        factor_series, pd.Series) else factor_series.astype(float)
    r = pd.Series(returns_series).astype(float) if not isinstance(
        returns_series, pd.Series) else returns_series.astype(float)
    if len(f) != len(r):
        size = min(len(f), len(r))
        f, r = f.iloc[:size], r.iloc[:size]
    mask = f.notna() & r.notna()
    f, r = f[mask].to_numpy(), r[mask].to_numpy()
    q = max(int(q or 5), 2)
    out: dict[str, float] = {"n": int(f.size)}
    if f.size < q:
        for i in range(1, q + 1):
            out[f"q{i}"] = 0.0
        return out
    order = np.argsort(f, kind="stable")
    buckets = np.array_split(order, q)
    for i, bucket in enumerate(buckets, start=1):
        out[f"q{i}"] = round(float(np.mean(r[bucket])) if bucket.size else 0.0, 6)
    return out
