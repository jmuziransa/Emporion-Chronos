"""Market data feeds — yfinance / ccxt (optional) + deterministic synthetic fallback.

Every fetcher is *best-effort*: optional libraries are imported lazily inside
``try`` blocks and any failure returns ``None`` so the data engine can fall
through to :func:`synthetic` — the offline generator that guarantees the whole
platform (backtests, lab, analytics, AI committee) works with zero external
dependencies.

The synthetic generator is a seeded random walk with regime shifts (bursty
drift segments) and per-symbol base prices, so:

* same symbol + timeframe + seed -> byte-identical candles (tests reproducible)
* every catalog symbol has a plausible price level (BTC ~65k, EURUSD ~1.08, …)

The default seed uses a **crc32** stable hash rather than the builtin
``hash()`` (which is salted per process) — cross-process determinism is
required because candles are cached in SQLite.
"""
from __future__ import annotations

import math
import random
import zlib
from datetime import datetime, timezone

# ---------------------------------------------------------------- timeframes
TIMEFRAME_SECONDS: dict[str, int] = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "8h": 28800,
    "12h": 43200, "1d": 86400,
}

# ---------------------------------------------------------------- symbols
BASE_PRICES: dict[str, float] = {
    # fx majors
    "EURUSD": 1.08, "GBPUSD": 1.27, "USDJPY": 149.50, "AUDUSD": 0.665,
    "USDCAD": 1.365, "USDCHF": 0.885, "NZDUSD": 0.61,
    # metals
    "XAUUSD": 2380.0, "XAGUSD": 28.5,
    # crypto
    "BTCUSD": 65000.0, "ETHUSD": 3500.0, "SOLUSD": 150.0, "XRPUSD": 0.62,
    # equities
    "AAPL": 190.0, "MSFT": 420.0, "NVDA": 120.0, "TSLA": 180.0,
    "AMZN": 185.0, "GOOGL": 175.0, "META": 480.0,
    # indices
    "US500": 5300.0, "SPXUSD": 5300.0, "NAS100": 18500.0, "US30": 39500.0,
    "GER40": 18200.0,
}
DEFAULT_BASE_PRICE = 100.0

CRYPTO_SYMBOLS = {"BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD"}
INDEX_SYMBOLS = {"US500", "SPXUSD", "NAS100", "US30", "GER40", "SPX"}
METAL_SYMBOLS = {"XAUUSD", "XAGUSD"}

# per-bar (1h) volatility by asset class
VOLATILITY: dict[str, float] = {
    "crypto": 0.015, "fx": 0.0011, "metal": 0.0045,
    "index": 0.006, "equity": 0.009,
}
VOLUME_BASE: dict[str, float] = {
    "crypto": 850.0, "fx": 1200.0, "metal": 3200.0,
    "index": 220_000.0, "equity": 1_800_000.0,
}


def stable_hash(text: str) -> int:
    """Deterministic cross-process hash (crc32) — builtin hash() is salted."""
    return zlib.crc32(str(text).encode("utf-8")) & 0xFFFFFFFF


def normalize_tf(timeframe: str) -> str:
    """Normalize a timeframe string to a known key (default ``1h``)."""
    tf = str(timeframe or "1h").strip().lower()
    return tf if tf in TIMEFRAME_SECONDS else "1h"


def tf_seconds(timeframe: str) -> int:
    return TIMEFRAME_SECONDS[normalize_tf(timeframe)]


def asset_class(symbol: str) -> str:
    """Coarse asset class used for volatility/volume defaults."""
    s = str(symbol or "").upper()
    if s in CRYPTO_SYMBOLS:
        return "crypto"
    if s in METAL_SYMBOLS:
        return "metal"
    if s in INDEX_SYMBOLS:
        return "index"
    if len(s) == 6 and s.endswith("USD"):
        return "fx"
    return "equity"


def base_price(symbol: str) -> float:
    return BASE_PRICES.get(str(symbol or "").upper(), DEFAULT_BASE_PRICE)


def _decimals(base: float) -> int:
    if base < 10.0:
        return 5
    if base < 100.0:
        return 3
    return 2


def _parse_end(end_ts) -> int | None:
    """Accept epoch seconds or an ISO string; return epoch seconds or None."""
    if end_ts is None:
        return None
    try:
        return int(end_ts)
    except (TypeError, ValueError):
        pass
    try:
        return int(datetime.fromisoformat(str(end_ts)).timestamp())
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- yfinance
_YF_TICKERS = {"US500": "^GSPC", "SPXUSD": "^GSPC", "NAS100": "^NDX",
               "US30": "^DJI", "GER40": "^GDAXI"}
_YF_INTERVALS = {"1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m",
                 "1h": "1h", "1d": "1d"}
_YF_PERIODS = {"1m": "7d", "5m": "60d", "15m": "60d", "30m": "60d",
               "1h": "730d", "1d": "5y"}


def _yf_ticker(symbol: str) -> str:
    if symbol in _YF_TICKERS:
        return _YF_TICKERS[symbol]
    if symbol in CRYPTO_SYMBOLS:
        return f"{symbol[:-3]}-USD"
    if len(symbol) == 6 and symbol.endswith("USD"):
        return f"{symbol}=X"     # fx pair convention, e.g. EURUSD=X
    return symbol                # plain equity ticker


def fetch_yfinance(symbol: str, timeframe: str = "1h", n: int = 500) -> list[dict] | None:
    """Best-effort OHLCV via yfinance (optional dependency).

    Returns ascending candle dicts or ``None`` on any problem (not installed,
    network error, unsupported interval …).  Never raises.
    """
    try:
        import yfinance as yf  # optional dependency — lazy import

        tf = normalize_tf(timeframe)
        if tf not in _YF_INTERVALS:
            return None
        df = yf.Ticker(_yf_ticker(symbol)).history(
            period=_YF_PERIODS[tf], interval=_YF_INTERVALS[tf])
        if df is None or df.empty:
            return None
        df = df.tail(max(2, int(n)))
        rows: list[dict] = []
        for idx, r in df.iterrows():
            try:
                ts = idx.tz_convert("UTC") if idx.tzinfo else idx.tz_localize("UTC")
            except (AttributeError, TypeError, ValueError):
                continue
            if not (float(r["Open"]) > 0):
                continue
            rows.append({
                "ts": ts.isoformat(timespec="seconds"),
                "open": float(r["Open"]), "high": float(r["High"]),
                "low": float(r["Low"]), "close": float(r["Close"]),
                "volume": float(r.get("Volume") or 0.0),
            })
        return rows or None
    except Exception:  # noqa: BLE001 — optional feed, always degrade to None
        return None


# ---------------------------------------------------------------- ccxt
def fetch_ccxt(symbol: str, timeframe: str = "1h", n: int = 500) -> list[dict] | None:
    """Best-effort OHLCV via ccxt (optional dependency, crypto only).

    Returns ascending candle dicts or ``None`` on any problem.  Never raises.
    """
    try:
        import ccxt  # optional dependency — lazy import

        if symbol not in CRYPTO_SYMBOLS:
            return None
        tf = normalize_tf(timeframe)
        exchange = ccxt.binance({"enableRateLimit": True})
        ohlcv = exchange.fetch_ohlcv(f"{symbol[:-3]}/USDT", tf, limit=int(n))
        rows = [{
            "ts": datetime.fromtimestamp(int(c[0]) / 1000.0, tz=timezone.utc
                                         ).isoformat(timespec="seconds"),
            "open": float(c[1]), "high": float(c[2]), "low": float(c[3]),
            "close": float(c[4]), "volume": float(c[5] or 0.0),
        } for c in (ohlcv or []) if c and len(c) >= 5]
        return rows or None
    except Exception:  # noqa: BLE001 — optional feed, always degrade to None
        return None


# ---------------------------------------------------------------- synthetic
def synthetic(symbol: str, timeframe: str = "1h", n: int = 500,
              seed: int | None = None, end_ts=None) -> list[dict]:
    """Deterministic OHLCV random walk with regime shifts (offline fallback).

    Parameters
    ----------
    symbol:    canonical symbol (drives base price + volatility regime)
    timeframe: any key of :data:`TIMEFRAME_SECONDS`
    n:         number of bars
    seed:      RNG seed; defaults to ``stable_hash(symbol) % 2**31`` so every
               process generates identical data for a given symbol
    end_ts:    optional anchor (epoch seconds or ISO string).  Defaults to the
               current time aligned down to the timeframe boundary.  Historical
               ranges pass their own anchor so backtests get stable data.

    The walk alternates drift regimes every 35–90 bars (bull/bear/chop) around
    a per-symbol base price with per-asset-class volatility.
    """
    if seed is None:
        seed = stable_hash(symbol) % 2 ** 31
    n = max(2, int(n))
    tf = tf_seconds(timeframe)
    anchor = _parse_end(end_ts)
    if anchor is None:
        anchor = int(datetime.now(timezone.utc).timestamp())
    end = (int(anchor) // tf) * tf

    sym = str(symbol or "").upper()
    base = base_price(sym)
    klass = asset_class(sym)
    vol = VOLATILITY.get(klass, 0.008) * math.sqrt(tf / 3600.0)
    vol_base = VOLUME_BASE.get(klass, 1000.0)
    dp = _decimals(base)

    rng = random.Random(seed)
    closes: list[float] = []
    price = base
    i = 0
    while i < n:
        seg_len = rng.randint(35, 90)
        drift = rng.choice((-1.8, -0.8, 0.0, 0.8, 1.8)) * vol * 0.25
        for _ in range(min(seg_len, n - i)):
            # gentle mean reversion keeps long series anchored near base
            revert = 0.005 * (base / price - 1.0) if price > 0 else 0.0
            price = max(price * (1.0 + drift + revert + rng.gauss(0.0, vol)),
                        base * 0.02)
            closes.append(price)
            i += 1

    rows: list[dict] = []
    for idx, close in enumerate(closes):
        open_ = closes[idx - 1] if idx else base
        wick = abs(rng.gauss(0.0, vol)) * 0.7 + vol * 0.05
        high = max(open_, close) * (1.0 + wick)
        low = min(open_, close) * (1.0 - wick)
        ts = datetime.fromtimestamp(end - (n - 1 - idx) * tf,
                                    tz=timezone.utc).isoformat(timespec="seconds")
        rows.append({
            "ts": ts,
            "open": round(open_, dp), "high": round(high, dp),
            "low": round(low, dp), "close": round(close, dp),
            "volume": round(vol_base * rng.uniform(0.35, 2.6), 2),
        })
    return rows
