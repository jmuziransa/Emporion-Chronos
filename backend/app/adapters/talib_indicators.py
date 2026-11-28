"""TA-Lib-style indicators — optional accelerated backend.

``talib_indicators`` is the optional backend behind our pure-pandas indicators
facade.  The real TA-Lib python wrapper (``talib``) needs the C library —
modern wheels bundle it — so this module prefers the lighter pure-python
packages first and only uses talib when present:

1. ``ta``          — pip install ta (pure python)
2. ``pandas_ta``   — pip install pandas-ta  (repo deleted from GitHub — pin!)
3. ``talib``       — pip install ta-lib (fast C, array-in/array-out)

Every wrapper takes a candles DataFrame and returns a pandas Series (or None
when no backend is available).  The lab builder implements its own pure-pandas
sma/ema/rsi/atr/macd/bbands/momentum/stoch — this module only ACCELERATES
quant-engine workloads when a backend exists.
"""
from __future__ import annotations

from typing import Any


def _backend():
    """Return (name, module) for the first available indicator backend."""
    try:
        import ta  # noqa: PLC0415
        return "ta", ta
    except ImportError:
        pass
    try:
        import pandas_ta  # noqa: PLC0415
        return "pandas_ta", pandas_ta
    except ImportError:
        pass
    try:
        import talib  # noqa: PLC0415
        return "talib", talib
    except ImportError:
        pass
    return None, None


def available() -> bool:
    return _backend()[0] is not None


def backend_name() -> str:
    name, _ = _backend()
    return name or ""


def _series(values: Any):
    """Backend output -> pandas Series (or None)."""
    if values is None:
        return None
    try:
        return values.astype(float)
    except AttributeError:           # already a plain array
        return values


def sma(candles, period: int = 20):
    name, mod = _backend()
    if name == "ta":
        return _series(mod.trend.SMAIndicator(candles["close"], period).sma_indicator())
    if name == "pandas_ta":
        return _series(mod.sma(candles["close"], length=period))
    if name == "talib":
        return _series(mod.SMA(candles["close"].to_numpy(), period))
    return None


def ema(candles, period: int = 20):
    name, mod = _backend()
    if name == "ta":
        return _series(mod.trend.EMAIndicator(candles["close"], period).ema_indicator())
    if name == "pandas_ta":
        return _series(mod.ema(candles["close"], length=period))
    if name == "talib":
        return _series(mod.EMA(candles["close"].to_numpy(), period))
    return None


def rsi(candles, period: int = 14):
    name, mod = _backend()
    if name == "ta":
        return _series(mod.momentum.RSIIndicator(candles["close"], period).rsi())
    if name == "pandas_ta":
        return _series(mod.rsi(candles["close"], length=period))
    if name == "talib":
        return _series(mod.RSI(candles["close"].to_numpy(), period))
    return None


def atr(candles, period: int = 14):
    name, mod = _backend()
    if name == "ta":
        return _series(mod.volatility.AverageTrueRange(
            candles["high"], candles["low"], candles["close"], period).average_true_range())
    if name == "pandas_ta":
        return _series(mod.atr(candles["high"], candles["low"], candles["close"],
                               length=period))
    if name == "talib":
        return _series(mod.ATR(candles["high"].to_numpy(), candles["low"].to_numpy(),
                               candles["close"].to_numpy(), period))
    return None


def macd(candles, fast: int = 12, slow: int = 26, signal: int = 9):
    name, mod = _backend()
    if name == "ta":
        macd_ind = mod.trend.MACD(candles["close"], slow, fast, signal)
        return {"macd": _series(macd_ind.macd()),
                "signal": _series(macd_ind.macd_signal()),
                "hist": _series(macd_ind.macd_diff())}
    if name == "pandas_ta":
        out = mod.macd(candles["close"], fast=fast, slow=slow, signal=signal)
        if out is None:
            return None
        cols = list(out.columns)
        return {"macd": out[cols[0]] if cols else None, "frame": out}
    if name == "talib":
        m, s, h = mod.MACD(candles["close"].to_numpy(), fast, slow, signal)
        return {"macd": _series(m), "signal": _series(s), "hist": _series(h)}
    return None
