"""Strategy Lab builder — pure-pandas indicators + the no-code rule DSL.

Everything here is deterministic, side-effect free and JSON-driven so the
REST API, the sandbox and the backtest engine can all share the exact same
strategy definition:

    config = {
        "rules": [
            {"if": {"left": "rsi_14", "op": "<", "right": 30},
             "then": {"action": "buy", "size_pct": 2}},
        ],
        "exit_rules": [
            {"if": {"left": "rsi_14", "op": ">", "right": 70},
             "then": {"action": "close"}},
        ],
    }

`left` / `right` operands are column refs ("close"), indicator refs
("rsi_14", "sma_50", "ema_20", "atr_14", "momentum_10", "macd",
"macd_signal", "bbands_upper", "stoch_k", ...) or plain numbers.
Ops: < <= > >= == cross_above cross_below.

`evaluate(config, df)` walks the candle DataFrame bar by bar and returns a
chronological list of intents:
    {"action": "buy|sell|close", "size_pct": float, "reason": str, "bar_ts": str}
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

__all__ = [
    "sma", "ema", "rsi", "atr", "macd", "bbands", "stoch", "momentum",
    "indicator_series", "evaluate", "evaluate_latest", "OPS",
]

# --------------------------------------------------------------------- helpers


def _series(values) -> pd.Series:
    """Coerce any array-like into a float Series."""
    if isinstance(values, pd.Series):
        return values.astype(float)
    return pd.Series([float(v) if v is not None else float("nan") for v in values])


# ------------------------------------------------------------------ indicators


def sma(values, period: int = 20) -> pd.Series:
    """Simple moving average (min_periods=1 so short histories still work)."""
    return _series(values).rolling(max(int(period), 1), min_periods=1).mean()


def ema(values, period: int = 20) -> pd.Series:
    """Exponential moving average (span parametrisation)."""
    return _series(values).ewm(span=max(int(period), 1), adjust=False).mean()


def rsi(values, period: int = 14) -> pd.Series:
    """Relative Strength Index, Wilder smoothing. Bounded to [0, 100]."""
    period = max(int(period), 1)
    s = _series(values)
    delta = s.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False).mean()
    out = 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    # avg_loss == 0 -> pure gain run -> RSI 100; both zero (flat) -> neutral 50
    pure_gain = (avg_loss == 0) & (avg_gain > 0)
    flat = (avg_loss == 0) & (avg_gain == 0)
    out = out.mask(pure_gain, 100.0).mask(flat, 50.0)
    return out.fillna(50.0)


def true_range(df: pd.DataFrame) -> pd.Series:
    """True range of an OHLC frame."""
    prev_close = df["close"].astype(float).shift(1)
    tr = pd.concat(
        [
            df["high"].astype(float) - df["low"].astype(float),
            (df["high"].astype(float) - prev_close).abs(),
            (df["low"].astype(float) - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range (Wilder smoothing)."""
    period = max(int(period), 1)
    return true_range(df).ewm(alpha=1.0 / period, adjust=False).mean()


def macd(values, fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, pd.Series]:
    """MACD line / signal line / histogram."""
    s = _series(values)
    line = ema(s, fast) - ema(s, slow)
    sig = line.ewm(span=max(int(signal), 1), adjust=False).mean()
    return {"macd": line, "macd_signal": sig, "macd_hist": line - sig}


def bbands(values, period: int = 20, std: float = 2.0) -> dict[str, pd.Series]:
    """Bollinger bands: mid = SMA(period), ± `std` rolling deviations."""
    period = max(int(period), 1)
    s = _series(values)
    mid = s.rolling(period, min_periods=1).mean()
    sd = s.rolling(period, min_periods=1).std(ddof=0).fillna(0.0)
    return {"bbands_mid": mid, "bbands_upper": mid + std * sd, "bbands_lower": mid - std * sd}


def stoch(df: pd.DataFrame, k_period: int = 14, d_period: int = 3) -> dict[str, pd.Series]:
    """Stochastic oscillator %K / %D, bounded to [0, 100]."""
    k_period = max(int(k_period), 1)
    d_period = max(int(d_period), 1)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    ll = low.rolling(k_period, min_periods=1).min()
    hh = high.rolling(k_period, min_periods=1).max()
    rng = (hh - ll).replace(0.0, np.nan)
    k = ((close - ll) / rng * 100.0).fillna(50.0)
    return {"stoch_k": k, "stoch_d": k.rolling(d_period, min_periods=1).mean()}


def momentum(values, period: int = 10) -> pd.Series:
    """Raw momentum: value now minus value `period` bars ago."""
    period = max(int(period), 1)
    s = _series(values)
    return s - s.shift(period)


# ------------------------------------------------------------ token resolution

_SIMPLE_RE = re.compile(r"^(sma|ema|rsi|atr|momentum)_(\d+)$", re.IGNORECASE)
_BBANDS_RE = re.compile(r"^bbands(?:(?:_(\d+))?_(upper|mid|lower))?$", re.IGNORECASE)
_STOCH_RE = re.compile(r"^stoch(?:_(\d+))?_([kd])?$", re.IGNORECASE)
_MACD_RE = re.compile(r"^macd(?:_(line|signal|hist))?$", re.IGNORECASE)

_MACD_KEYS = {"line": "macd", "signal": "macd_signal", "hist": "macd_hist", None: "macd"}


def indicator_series(df: pd.DataFrame, token: str, cache: dict | None = None) -> pd.Series | None:
    """Resolve an indicator token ("rsi_14", "sma_50", "bbands_upper", ...)
    against a candle DataFrame. Returns None when the token is not an
    indicator reference. `cache` (dict) memoises computations per token."""
    if not isinstance(token, str):
        return None
    key = token.strip().lower()
    if cache is not None and key in cache:
        return cache[key]

    out: pd.Series | None = None
    m = _SIMPLE_RE.match(key)
    if m:
        name, period = m.group(1).lower(), int(m.group(2))
        if name == "sma":
            out = sma(df["close"], period)
        elif name == "ema":
            out = ema(df["close"], period)
        elif name == "rsi":
            out = rsi(df["close"], period)
        elif name == "atr":
            out = atr(df, period)
        elif name == "momentum":
            out = momentum(df["close"], period)
    if out is None:
        m = _MACD_RE.match(key)
        if m:
            out = macd(df["close"])[_MACD_KEYS[(m.group(1) or "").lower() or None]]
    if out is None:
        m = _BBANDS_RE.match(key)
        if m:
            period = int(m.group(1) or 20)
            band = (m.group(2) or "mid").lower()
            out = bbands(df["close"], period)[f"bbands_{band}"]
    if out is None:
        m = _STOCH_RE.match(key)
        if m:
            period = int(m.group(1) or 14)
            which = (m.group(2) or "k").lower()
            out = stoch(df, period)[f"stoch_{which}"]

    if out is not None and cache is not None:
        cache[key] = out
    return out


def _resolve(df: pd.DataFrame, token: Any, cache: dict) -> pd.Series | float | None:
    """Resolve a DSL operand -> Series / scalar float / None (unknown)."""
    if isinstance(token, bool):
        return None
    if isinstance(token, (int, float)):
        return float(token)
    if not isinstance(token, str):
        return None
    token = token.strip()
    try:
        return float(token)
    except ValueError:
        pass
    low = token.lower()
    if low in ("open", "high", "low", "close", "volume") and low in df.columns:
        return df[low].astype(float)
    if token in df.columns and np.issubdtype(df[token].dtype, np.number):
        return df[token].astype(float)
    return indicator_series(df, token, cache)


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


# ------------------------------------------------------------------ rule DSL

OPS = ("<", "<=", ">", ">=", "==", "cross_above", "cross_below")


def _condition_mask(df: pd.DataFrame, cond: dict, cache: dict) -> pd.Series | None:
    """Evaluate one {"left","op","right"} condition into a boolean Series."""
    if not isinstance(cond, dict):
        return None
    op = str(cond.get("op", "")).strip().lower()
    if op not in OPS:
        return None
    left = _resolve(df, cond.get("left"), cache)
    right = _resolve(df, cond.get("right"), cache)
    if left is None or right is None:
        return None
    if not isinstance(left, pd.Series):
        left = pd.Series([float(left)] * len(df), index=df.index)
    if not isinstance(right, pd.Series):
        right = pd.Series([float(right)] * len(df), index=df.index)

    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    if op == ">=":
        return left >= right
    if op == "==":
        return (left - right).abs() < 1e-9
    if op == "cross_above":  # was <= , now >
        return (left > right) & (left.shift(1) <= right.shift(1))
    if op == "cross_below":  # was >= , now <
        return (left < right) & (left.shift(1) >= right.shift(1))
    return None


def _intent_from(cond: dict, then: dict, bar_ts: str, bar_index: int,
                 left_v, right_v) -> dict:
    then = then or {}
    intent = {
        "action": str(then.get("action", "buy")).lower(),
        "size_pct": float(then.get("size_pct", 2.0) or 0.0),
        "reason": f"{cond.get('left')}={_fmt(left_v)} {cond.get('op')} "
                  f"{cond.get('right')}={_fmt(right_v)}",
        "bar_ts": bar_ts,
        "bar_index": bar_index,
    }
    # pass optional execution hints straight through (sl/tp/limits/...)
    for key in ("order_type", "limit_price", "price", "sl", "tp", "sl_pct", "tp_pct",
                "trail_pct", "trailing_pct", "fraction", "symbol"):
        if key in then and then[key] is not None:
            intent[key] = then[key]
    return intent


def evaluate(config: dict, df: pd.DataFrame) -> list[dict]:
    """Evaluate a builder config over a candle DataFrame.

    Returns chronological intents; every matching bar of every rule emits one
    intent. Entry rules ("rules") run first, then "exit_rules".
    """
    if not isinstance(config, dict) or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    cache: dict = {}
    ts_col = (df["ts"].astype(str) if "ts" in df.columns
              else pd.Series([str(i) for i in range(len(df))], index=df.index))

    intents: list[tuple[int, dict]] = []
    for section in ("rules", "exit_rules"):
        for rule in config.get(section) or []:
            if not isinstance(rule, dict):
                continue
            cond = rule.get("if")
            if not isinstance(cond, dict):
                continue
            mask = _condition_mask(df, cond, cache)
            if mask is None:
                continue
            left = _resolve(df, cond.get("left"), cache)
            right = _resolve(df, cond.get("right"), cache)
            for idx in df.index[mask.fillna(False)]:
                i = df.index.get_loc(idx)
                left_v = float(left.iloc[i]) if isinstance(left, pd.Series) else left
                right_v = float(right.iloc[i]) if isinstance(right, pd.Series) else right
                intents.append((i, _intent_from(cond, rule.get("then"),
                                                str(ts_col.iloc[i]), i, left_v,
                                                right_v)))
    intents.sort(key=lambda pair: pair[0])
    return [intent for _, intent in intents]


def evaluate_latest(config: dict, df: pd.DataFrame) -> list[dict]:
    """Intents fired on the most recent bar only (live engine evaluation)."""
    if not isinstance(df, pd.DataFrame) or df.empty:
        return []
    last_ts = str(df["ts"].iloc[-1]) if "ts" in df.columns else str(len(df) - 1)
    return [i for i in evaluate(config, df) if str(i.get("bar_ts")) == last_ts]
