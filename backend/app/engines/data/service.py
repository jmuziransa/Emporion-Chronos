"""Data engine — market data ingestion, storage, alt data and sentiment.

The data engine is the platform's single market-data interface: every other
engine (lab, backtest, quant, analytics, ai) reads candles through it.  The
public candle shape is a plain dict ``{"ts": <ISO UTC str>, "open", "high",
"low", "close", "volume"}`` in ascending time order.

Key public methods (the interface other engines code against):

* ``ensure_candles(symbol, timeframe, start=None, end=None, source=None)``
  -> ``list[dict]`` — fills the cache via feeds (yfinance / ccxt optional,
  deterministic synthetic fallback) and returns the cached window.
* ``latest(symbol, timeframe, limit=100)`` -> ``list[dict]`` — from cache.
* ``to_frame(symbol, timeframe, limit=500)`` -> ``pandas.DataFrame``.
* ``canonical(symbol)`` / ``broker_symbol(symbol, platform)`` — symbol
  normalization ("BTC/USDT", "BTCUSDT", "XBTUSD", "EURUSD.m" -> canonical).
* ``symbols()`` — the ~20-symbol catalog.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from datetime import datetime, timezone

import pandas as pd

from ..core.pausing import engine_paused
from ...database import Database, now
from ...events import EventBus
from . import altdata, feeds, storage
from . import sentiment as sentiment_mod
from . import worldmonitor as worldmonitor_mod

# ---------------------------------------------------------------- catalog
# (symbol, display name, asset class, preferred source)
SYMBOL_CATALOG: list[tuple[str, str, str, str]] = [
    ("EURUSD", "Euro / US Dollar", "forex", "synthetic"),
    ("GBPUSD", "British Pound / US Dollar", "forex", "synthetic"),
    ("USDJPY", "US Dollar / Japanese Yen", "forex", "synthetic"),
    ("XAUUSD", "Gold / US Dollar", "commodity", "synthetic"),
    ("AUDUSD", "Australian Dollar / US Dollar", "forex", "synthetic"),
    ("USDCAD", "US Dollar / Canadian Dollar", "forex", "synthetic"),
    ("BTCUSD", "Bitcoin / US Dollar", "crypto", "ccxt"),
    ("ETHUSD", "Ethereum / US Dollar", "crypto", "ccxt"),
    ("SOLUSD", "Solana / US Dollar", "crypto", "ccxt"),
    ("XRPUSD", "Ripple / US Dollar", "crypto", "ccxt"),
    ("AAPL", "Apple Inc.", "equity", "yfinance"),
    ("MSFT", "Microsoft Corp.", "equity", "yfinance"),
    ("NVDA", "NVIDIA Corp.", "equity", "yfinance"),
    ("TSLA", "Tesla Inc.", "equity", "yfinance"),
    ("AMZN", "Amazon.com Inc.", "equity", "yfinance"),
    ("GOOGL", "Alphabet Inc.", "equity", "yfinance"),
    ("US500", "S&P 500 Index", "index", "yfinance"),
    ("NAS100", "Nasdaq 100 Index", "index", "yfinance"),
    ("US30", "Dow Jones Industrial Average", "index", "yfinance"),
    ("GER40", "DAX 40 Index", "index", "yfinance"),
]

# platform -> symbol suffix added by broker_symbol() (all empty by default;
# override via settings attr ``broker_symbol_suffixes``)
BROKER_SUFFIXES: dict[str, str] = {
    "mt5": "", "mt4": "", "paper": "", "tradelocker": "", "matchtrader": "",
    "ctrader": "", "dxtrade": "", "ibkr": "", "alpaca": "", "tradier": "",
    "crypto": "",
}

# ---------------------------------------------------------------- canonical
_STRIP_SUFFIXES = (".MICRO", ".M", "-ECN", "-PRO", ".PRO", ".ECN", "#")
_SEPARATORS = "/-_ :#."
_QUOTE_MAP = {"USDT": "USD", "USDC": "USD", "BUSD": "USD"}


def canonical(symbol: str) -> str:
    """Normalize any broker/exchange symbol to the canonical platform form.

    "BTC/USDT" -> "BTCUSD", "BTCUSDT" -> "BTCUSD", "XBTUSD" -> "BTCUSD",
    "EURUSD.m" -> "EURUSD", "eurusd" -> "EURUSD" (suffixes ``.m``/``-ecn``/
    ``#``/``.pro``/``.micro`` stripped, separators removed, quote normalized).
    """
    raw = str(symbol or "").strip()
    if not raw:
        return ""
    s = raw.upper()
    changed = True
    while changed:
        changed = False
        for suffix in _STRIP_SUFFIXES:
            if s.endswith(suffix) and len(s) > len(suffix):
                s = s[:-len(suffix)]
                changed = True
    s = "".join(ch for ch in s if ch not in _SEPARATORS)
    for quote, repl in _QUOTE_MAP.items():
        if s.endswith(quote) and len(s) > len(quote):
            s = s[:-len(quote)] + repl
    if s.startswith("XBT"):
        s = "BTC" + s[3:]
    return s or raw.upper()


def broker_symbol(symbol: str, platform: str = "mt5",
                  suffixes: dict | None = None) -> str:
    """Inverse of canonical(): canonical symbol + platform suffix mapping."""
    mapping = dict(BROKER_SUFFIXES)
    if suffixes:
        mapping.update({str(k).lower(): str(v) for k, v in suffixes.items()})
    return canonical(symbol) + mapping.get(str(platform or "").lower(), "")


def symbols() -> list[dict]:
    """The known-symbol catalog (symbol, name, asset_class, source)."""
    return [{"symbol": s, "name": n, "asset_class": c, "source": src}
            for s, n, c, src in SYMBOL_CATALOG]


class DataEngine:
    """Market data supervisor — candles cache, alt data, sentiment."""

    name = "data"
    SENTIMENT_REFRESH_SEC = 60.0

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj=None, hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.cycles = 0
        self.started_at: str | None = None
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None
        self._last_sentiment_at: float = 0.0
        self._sentiment_cache: dict | None = None
        self._candles_cached = 0
        overrides = getattr(settings_obj, "broker_symbol_suffixes", None) \
            if settings_obj else None
        self._suffixes = dict(overrides) if isinstance(overrides, dict) else {}

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self._task is not None:
            return
        self._stop.clear()
        self.started_at = now()
        interval = 60.0
        if self.settings:
            interval = float(getattr(self.settings, "data_interval_sec", 60.0) or 60.0)
        self._task = asyncio.create_task(self._run(interval))
        self.bus.emit(None, "engine.started", {"engine": self.name, "at": self.started_at})

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            with contextlib.suppress(asyncio.CancelledError):
                self._task.cancel()
                await asyncio.gather(self._task, return_exceptions=True)
        self._task = None

    async def _run(self, interval: float) -> None:
        while not self._stop.is_set():
            try:
                if not engine_paused(self.db, self.name):
                    await self.run_cycle()
            except Exception as exc:  # noqa: BLE001 — keep the loop alive
                self.last_error = f"{type(exc).__name__}: {exc}"
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    async def run_cycle(self) -> dict:
        """One supervision tick: refresh the sentiment snapshot (>= 60 s apart)."""
        self.cycles += 1
        self.last_cycle_at = now()
        refreshed = False
        score: int | None = None
        if time.time() - self._last_sentiment_at >= self.SENTIMENT_REFRESH_SEC:
            try:
                snap = sentiment_mod.fear_greed(self)
                self._last_sentiment_at = time.time()
                score = snap.get("score")
                with contextlib.suppress(Exception):
                    self._sentiment_cache = sentiment_mod.combined(self)
                refreshed = True
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{type(exc).__name__}: {exc}"
        out = {"candles_cached": self._candles_cached,
               "sentiment_refreshed": refreshed, "sentiment": score}
        self._candles_cached = 0
        return out

    # ------------------------------------------------------------ candles
    def ensure_candles(self, symbol: str, timeframe: str = "1h",
                       start: str | None = None, end: str | None = None,
                       source: str | None = None) -> list[dict]:
        """Return ascending candles for the window, filling the cache if needed.

        Feed order: explicit ``source`` routes to one feed; otherwise yfinance
        (optional) -> ccxt (optional) -> deterministic synthetic generator.
        Cached windows are served without refetching (freshness: last bar
        within 2 timeframes of now).
        """
        sym = canonical(symbol)
        if not sym:
            return []
        tf = feeds.normalize_tf(timeframe)
        tf_sec = feeds.tf_seconds(tf)
        n = 500

        cached = storage.query_candles(self.db, sym, tf, start=start, end=end,
                                       limit=5000)
        if start or end:
            if len(cached) >= 2:
                return cached
        elif len(cached) >= 200:
            try:
                last = datetime.fromisoformat(cached[-1]["ts"])
                if last.tzinfo is None:
                    last = last.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - last).total_seconds()
                if age <= 2 * tf_sec + 5:
                    return cached[-n:]
            except ValueError:
                return cached[-n:]

        rows: list[dict] | None = None
        used = "synthetic"
        if source != "synthetic":
            if source in (None, "yfinance"):
                rows = feeds.fetch_yfinance(sym, tf, n)
                if rows is not None:
                    used = "yfinance"
            if rows is None and source in (None, "ccxt"):
                rows = feeds.fetch_ccxt(sym, tf, n)
                if rows is not None:
                    used = "ccxt"
        if rows is None:
            # anchor the synthetic window to the requested range so historical
            # backtest windows are stable across regenerations
            anchor = None
            if end:
                anchor = end
            elif start:
                try:
                    start_dt = datetime.fromisoformat(str(start))
                    if start_dt.tzinfo is None:
                        start_dt = start_dt.replace(tzinfo=timezone.utc)
                    anchor = (start_dt.timestamp() + n * tf_sec)
                except ValueError:
                    anchor = None
            rows = feeds.synthetic(sym, tf, n=n, end_ts=anchor)
            used = "synthetic"

        stamped = [{**r, "symbol": sym, "timeframe": tf, "source": used}
                   for r in rows]
        self._candles_cached += storage.upsert_candles(self.db, stamped)
        limit = 5000 if (start or end) else n
        return storage.query_candles(self.db, sym, tf, start=start, end=end,
                                     limit=limit)

    def latest(self, symbol: str, timeframe: str = "1h", limit: int = 100) -> list[dict]:
        """Most recent candles from cache (fetches synthetic when cold)."""
        sym = canonical(symbol)
        tf = feeds.normalize_tf(timeframe)
        limit = max(1, int(limit))
        rows = storage.query_candles(self.db, sym, tf, limit=limit)
        if not rows:
            self.ensure_candles(sym, tf)
            rows = storage.query_candles(self.db, sym, tf, limit=limit)
        return rows

    def to_frame(self, symbol: str, timeframe: str = "1h",
                 limit: int = 500) -> pd.DataFrame:
        """Cached candles as a DataFrame (ts,open,high,low,close,volume)."""
        sym = canonical(symbol)
        tf = feeds.normalize_tf(timeframe)
        rows = storage.query_candles(self.db, sym, tf, limit=max(1, int(limit)))
        if not rows:
            self.ensure_candles(sym, tf)
            return storage.to_frame(self.db, sym, tf, limit=max(1, int(limit)))
        return storage.to_frame(self.db, sym, tf, limit=max(1, int(limit)))

    def export_csv(self, symbol: str, timeframe: str = "1h") -> str:
        """Cached history as CSV text (downloads from the market API)."""
        sym = canonical(symbol)
        tf = feeds.normalize_tf(timeframe)
        return storage.export_csv(self.db, sym, tf)

    # ------------------------------------------------------------ symbols
    @staticmethod
    def canonical(symbol: str) -> str:
        return canonical(symbol)

    def broker_symbol(self, symbol: str, platform: str = "mt5") -> str:
        return broker_symbol(symbol, platform, self._suffixes)

    @staticmethod
    def symbols() -> list[dict]:
        return symbols()

    # ------------------------------------------------------------ alt data
    @staticmethod
    def calendar() -> list[dict]:
        return altdata.calendar()

    @staticmethod
    def news() -> list[dict]:
        return altdata.news()

    @staticmethod
    def next_events(hours: float = 24) -> list[dict]:
        return altdata.next_events(hours)

    @staticmethod
    def earnings(symbol: str | None = None) -> list[dict]:
        return altdata.earnings(symbol)

    @staticmethod
    def on_chain() -> dict:
        return altdata.on_chain()

    def news_window(self, minutes: int = 15) -> bool:
        """High-impact event within ±minutes of now (automation metric)."""
        return sentiment_mod.news_window(self, minutes)

    # ------------------------------------------------------------ sentiment
    def fear_greed(self) -> dict:
        """Fear & greed proxy (0..100) — persists a sentiment snapshot."""
        return sentiment_mod.fear_greed(self)

    def news_sentiment(self, symbol: str | None = None) -> list[dict]:
        return sentiment_mod.news_sentiment(self, symbol)

    def combined_sentiment(self) -> dict:
        return sentiment_mod.combined(self)

    def sentiment(self) -> dict:
        """Cached combined snapshot (computes on first call) — AI agent input."""
        if self._sentiment_cache is None:
            with contextlib.suppress(Exception):
                self._sentiment_cache = sentiment_mod.combined(self)
        return self._sentiment_cache or {}

    def sentiment_snapshots(self, limit: int = 50) -> list[dict]:
        return sentiment_mod.recent_snapshots(self, limit)

    # ------------------------------------------------------------ worldmonitor
    def _monitor_url(self) -> str:
        if self.settings:
            return str(getattr(self.settings, "monitor_api_url", "") or "")
        return ""

    def worldmonitor_pull(self, path: str = "/api/status", timeout: float = 2.0) -> dict:
        return worldmonitor_mod.pull(self._monitor_url(), path, timeout)

    def worldmonitor_status(self) -> dict:
        return worldmonitor_mod.status(self._monitor_url())

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        last = None
        with contextlib.suppress(Exception):
            row = self.db.one("SELECT score FROM sentiment_snapshots "
                              "ORDER BY ts DESC LIMIT 1")
            last = row["score"] if row else None
        return {
            "engine": self.name,
            "name": self.name,
            "state": "running" if self._task is not None else "idle",
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
            "symbols": len(SYMBOL_CATALOG),
            "candles_cached": storage.candle_count(self.db),
            "last_sentiment": last,
        }
