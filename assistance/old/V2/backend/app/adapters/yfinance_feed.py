"""yfinance feed — optional market data source for the data engine.

``fetch(symbol, period, interval)`` wraps ``yf.Ticker(...).history()`` and
returns plain candle dicts.  yfinance is NOT part of the base install — the
import is lazy and any failure returns ``None`` so the data engine can fall
back to its deterministic synthetic generator (works offline).

Gotchas (from the integration matrix): unofficial Yahoo API — rate limits
(cookie/crumb caching), intraday limited to the last 60 days, Apache-2.0.
"""
from __future__ import annotations

from typing import Any


def available() -> bool:
    try:
        import yfinance  # noqa: F401, PLC0415 — lazy availability probe
        return True
    except ImportError:
        return False


def fetch(symbol: str, period: str = "1mo",
          interval: str = "1h") -> list[dict[str, Any]] | None:
    """Fetch OHLCV candles from Yahoo Finance.

    Returns a list of ``{"ts", "open", "high", "low", "close", "volume"}``
    dicts (ascending), or ``None`` when yfinance is not installed / the
    request fails — callers fall back to synthetic data.
    """
    try:
        import yfinance as yf  # noqa: PLC0415 — deliberate lazy import
    except ImportError:
        return None
    try:
        hist = yf.Ticker(symbol).history(period=period, interval=interval,
                                         auto_adjust=True, raise_errors=False)
        if hist is None or hist.empty:
            return None
        out: list[dict[str, Any]] = []
        for ts, row in hist.iterrows():
            out.append({
                "ts": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
                "open": float(row.get("Open", 0.0) or 0.0),
                "high": float(row.get("High", 0.0) or 0.0),
                "low": float(row.get("Low", 0.0) or 0.0),
                "close": float(row.get("Close", 0.0) or 0.0),
                "volume": float(row.get("Volume", 0.0) or 0.0),
            })
        return out
    except Exception:  # noqa: BLE001 — network/scrape failures must not crash
        return None
