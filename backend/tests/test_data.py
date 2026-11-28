"""Data engine tests — canonical symbols, synthetic determinism, storage
roundtrip, catalog shape, sentiment bounds, worldmonitor fallback."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.database import Database
from app.events import EventBus
from app.engines.data import altdata, feeds, sentiment, storage
from app.engines.data.service import DataEngine, broker_symbol, canonical


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "data.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def engine(db, bus):
    return DataEngine(db, bus, {}, None, hub=None)


# ---------------------------------------------------------------- canonical
def test_canonical_broker_and_exchange_forms():
    assert canonical("BTC/USDT") == "BTCUSD"
    assert canonical("BTCUSDT") == "BTCUSD"
    assert canonical("XBTUSD") == "BTCUSD"
    assert canonical("EURUSD.m") == "EURUSD"
    assert canonical("eurusd") == "EURUSD"
    assert canonical("EURUSD-ecn") == "EURUSD"
    assert canonical("XAUUSD#") == "XAUUSD"
    assert canonical("BTCUSD.pro") == "BTCUSD"
    assert canonical("EURUSD.micro") == "EURUSD"
    assert canonical("btcusdt.m") == "BTCUSD"


def test_canonical_degenerate_inputs():
    assert canonical("") == ""
    assert canonical("  EURUSD  ") == "EURUSD"
    assert canonical("eur/usd") == "EURUSD"


def test_broker_symbol_platform_suffixes():
    assert broker_symbol("EURUSD.m", "mt5") == "EURUSD"
    assert broker_symbol("BTC/USDT", "mt4") == "BTCUSD"
    # configurable suffix map; unknown platforms get no suffix by default
    assert broker_symbol("EURUSD", "mt5", {"mt5": ".m"}) == "EURUSD.m"
    assert broker_symbol("BTCUSD", "some-unknown-platform") == "BTCUSD"


# ---------------------------------------------------------------- synthetic
def test_synthetic_deterministic_same_seed():
    a = feeds.synthetic("BTCUSD", "1h", 100, seed=42)
    b = feeds.synthetic("BTCUSD", "1h", 100, seed=42)
    assert a == b
    assert [c["close"] for c in a] == [c["close"] for c in b]


def test_synthetic_default_seed_stable_per_symbol():
    a = feeds.synthetic("EURUSD", "1h", 60)
    b = feeds.synthetic("EURUSD", "1h", 60)
    assert [c["close"] for c in a] == [c["close"] for c in b]
    c = feeds.synthetic("GBPUSD", "1h", 60)
    assert [x["close"] for x in a] != [x["close"] for x in c]


def test_synthetic_shape_and_ascending_timestamps():
    rows = feeds.synthetic("AAPL", "1h", 50, seed=7)
    assert len(rows) == 50
    assert all(set(r) == {"ts", "open", "high", "low", "close", "volume"}
               for r in rows)
    assert [r["ts"] for r in rows] == sorted(r["ts"] for r in rows)
    for r in rows:
        assert r["low"] <= min(r["open"], r["close"]) <= r["high"]


def test_synthetic_base_prices_and_regimes():
    btc = feeds.synthetic("BTCUSD", "1h", 400, seed=3)
    closes = [c["close"] for c in btc]
    # mean-reverting regimes keep the walk anchored near the 65k base
    assert 12_000 < min(closes) and max(closes) < 200_000
    # a pure random walk with regimes must actually move
    assert max(closes) - min(closes) > 1_000
    assert feeds.base_price("BTCUSD") == 65_000.0
    assert feeds.base_price("EURUSD") == 1.08
    assert feeds.base_price("AAPL") == 190.0


def test_optional_feeds_degrade_to_none():
    # ccxt path is crypto-only: non-crypto symbols return None without importing
    assert feeds.fetch_ccxt("EURUSD", "1h", 10) is None
    assert feeds.fetch_ccxt("NOTASYMBOL", "1h", 10) is None
    # yfinance either works or degrades — never raises either way
    out = feeds.fetch_yfinance("EURUSD", "1h", 10)
    assert out is None or (isinstance(out, list) and "ts" in out[0])


# ---------------------------------------------------------------- storage
def test_storage_roundtrip_and_frame(db):
    rows = [{**r, "symbol": "BTCUSD", "timeframe": "1h", "source": "synthetic"}
            for r in feeds.synthetic("BTCUSD", "1h", 30, seed=9)]
    inserted = storage.upsert_candles(db, rows)
    assert inserted == 30
    got = storage.query_candles(db, "BTCUSD", "1h")
    assert len(got) == 30
    assert got[0]["ts"] == rows[0]["ts"]
    assert got[-1]["close"] == rows[-1]["close"]
    # upsert is idempotent on (symbol, timeframe, ts)
    storage.upsert_candles(db, rows)
    assert len(storage.query_candles(db, "BTCUSD", "1h", limit=1000)) == 30
    frame = storage.to_frame(db, "BTCUSD", "1h", limit=10)
    assert list(frame.columns) == ["ts", "open", "high", "low", "close", "volume"]
    assert len(frame) == 10
    csv = storage.export_csv(db, "BTCUSD", "1h")
    assert csv.startswith("ts,open,high,low,close,volume")
    assert csv.count("\n") >= 30


def test_storage_range_filter_and_malformed_rows(db):
    rows = [{**r, "symbol": "EURUSD", "timeframe": "1h"}
            for r in feeds.synthetic("EURUSD", "1h", 20, seed=5)]
    storage.upsert_candles(db, rows)
    mid = rows[10]["ts"]
    window = storage.query_candles(db, "EURUSD", "1h", start=mid)
    assert all(r["ts"] >= mid for r in window)
    # malformed rows are skipped, not fatal
    assert storage.upsert_candles(db, [{"symbol": "X"}]) == 0


# ---------------------------------------------------------------- engine API
def test_ensure_candles_synthetic_and_cache(engine, db):
    candles = engine.ensure_candles("BTC/USDT", "1h")
    assert len(candles) == 500
    assert candles[0]["ts"] < candles[-1]["ts"]
    assert storage.candle_count(db, "BTCUSD", "1h") == 500
    # second call serves the cache (no extra rows)
    again = engine.ensure_candles("BTCUSD", "1h")
    assert len(again) == 500
    assert storage.candle_count(db, "BTCUSD", "1h") == 500


def test_latest_and_to_frame(engine):
    candles = engine.latest("ETHUSD", "1h", 25)
    assert len(candles) == 25
    frame = engine.to_frame("ETHUSD", "1h", 40)
    assert len(frame) == 40
    assert list(frame.columns) == ["ts", "open", "high", "low", "close", "volume"]


def test_symbols_catalog_shape():
    catalog = DataEngine.symbols()
    assert len(catalog) == 20
    assert all(set(s) == {"symbol", "name", "asset_class", "source"}
               for s in catalog)
    tickers = {s["symbol"] for s in catalog}
    assert {"EURUSD", "GBPUSD", "USDJPY", "XAUUSD"} <= tickers
    assert {"BTCUSD", "ETHUSD", "SOLUSD"} <= tickers
    assert {"AAPL", "MSFT", "NVDA", "TSLA", "AMZN"} <= tickers
    assert {"US500", "NAS100"} <= tickers


async def test_run_cycle_refreshes_sentiment_rate_limited(engine):
    first = await engine.run_cycle()
    assert first["sentiment_refreshed"] is True
    assert 0 <= first["sentiment"] <= 100
    # within 60 s the snapshot is NOT refreshed again
    second = await engine.run_cycle()
    assert second["sentiment_refreshed"] is False


def test_engine_status_snapshot(engine):
    st = engine.status()
    assert st["engine"] == "data" and st["state"] in ("running", "idle")
    assert st["symbols"] == 20


# ---------------------------------------------------------------- alt data
def test_altdata_calendar_news_and_placeholders():
    cal = altdata.calendar()
    assert len(cal) >= 1 and "event" in cal[0]
    assert len(altdata.news()) >= 1
    assert altdata.earnings() == []          # sample calendar has none
    assert altdata.on_chain() == {"available": False,
                                  "reason": "on-chain provider not configured"}


def test_next_events_weekly_expansion():
    # Thursday 2026-11-26, 15:00 UTC — jobless claims hit at 15:30
    now = datetime(2026, 11, 26, 15, 0, tzinfo=timezone.utc)
    events = altdata.next_events(hours=1, now=now)
    claims = [e for e in events if "Jobless" in e["event"]]
    assert claims and claims[0]["at"].startswith("2026-11-26T15:30")
    assert claims[0]["impact"] == "medium" and claims[0]["source"] == "calendar"
    # 16:00 — the 15:30 release is 30 min past, out of the window
    later = altdata.next_events(hours=1, now=now + timedelta(hours=1))
    assert not any("Jobless" in e["event"] for e in later)


# ---------------------------------------------------------------- sentiment
def test_fear_greed_bounds_label_and_persistence(engine, db):
    snap = engine.fear_greed()
    assert 0 <= snap["score"] <= 100
    assert snap["label"] in ("Extreme Fear", "Fear", "Neutral", "Greed",
                             "Extreme Greed")
    assert snap["source"] == "proxy" and "components" in snap
    row = db.one("SELECT * FROM sentiment_snapshots ORDER BY ts DESC LIMIT 1")
    assert row is not None and row["asset"] == "GLOBAL"
    assert 0 <= row["score"] <= 100


def test_news_sentiment_lexicon_scores(engine):
    assert sentiment.score_text("Stocks surge to record high on strong profits") > 0
    assert sentiment.score_text("Markets plunge on recession warning and losses") < 0
    assert sentiment.score_text("Weekly schedule update") == 0.0
    # engine-level shape
    rows = engine.news_sentiment()
    assert rows and all(set(r) == {"title", "sentiment", "source", "ts"}
                        for r in rows)
    assert all(-1.0 <= r["sentiment"] <= 1.0 for r in rows)


def test_combined_sentiment_structure(engine):
    combined = engine.combined_sentiment()
    assert set(combined) >= {"fear_greed", "news", "assets"}
    assert 0 <= combined["fear_greed"]["score"] <= 100
    assert isinstance(combined["assets"], dict)


# ---------------------------------------------------------------- worldmonitor
def test_worldmonitor_unconfigured(engine):
    out = engine.worldmonitor_pull()
    assert out == {"available": False,
                   "reason": "worldmonitor not configured"}
    assert engine.worldmonitor_status()["available"] is False


def test_worldmonitor_module_unreachable():
    from app.engines.data import worldmonitor
    out = worldmonitor.pull("http://127.0.0.1:1/", "/api/status", timeout=0.2)
    assert out["available"] is False and "reason" in out
