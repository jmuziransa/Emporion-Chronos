"""The analysis suite (Plan §38): the screener with its MEASURED budget
gate (500 ms / 200 symbols), the overview's stated formulas, the
federation views over HTTP, and §35.3's honesty on DOM and tape."""

import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.market import Instrument


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def venue(db):
    from app.models.trading import Venue

    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
              paper_default=True)
    db.add(v)
    db.commit()
    return v


def _seed_instrument(db, venue_id, symbol, closes, timeframe="M1"):
    """Bars straight into the record (the screener's own source)."""
    from app.models.market import Bar

    instrument = Instrument(venue_id=venue_id, native_symbol=symbol, symbol=symbol,
                             kind="forex")
    db.add(instrument)
    db.flush()
    t0 = datetime(2026, 10, 5, 9, 0, tzinfo=timezone.utc)
    for i, close in enumerate(closes):
        db.add(Bar(instrument_id=instrument.id, timeframe=timeframe,
                   bar_ts=t0 + timedelta(minutes=i), open=close, high=close + 0.0002,
                   low=close - 0.0002, close=close, volume=100.0 + i))
    db.commit()
    return instrument


# -- the screener (§38, Table 11's gate) -----------------------------------------

def test_screener_meets_its_budget_on_200_symbols(client, auth, db, user, venue):
    """The 500 ms / 200-symbol budget is part of the contract — measured
    in the response, asserted by the test."""
    closes = [1.0800 + 0.0001 * i for i in range(30)]
    for n in range(200):
        _seed_instrument(db, venue.id, f"S{n:03d}", closes)
    db.commit()

    body = client.get("/api/analysis/screener", headers=auth,
                      params={"timeframe": "M1", "window": 30}).json()
    assert body["symbols"] == 200
    assert body["within_budget"] is True
    assert body["elapsed_ms"] < 500.0            # the gate, as a test
    assert body["sample_range"]["first"] < body["sample_range"]["last"]  # §27.2


def test_screener_metrics_and_honest_gaps(client, auth, db, user, venue):
    closes = [1.0800, 1.0810, 1.0830, 1.0820, 1.0850]
    _seed_instrument(db, venue.id, "EURUSD", closes)
    _seed_instrument(db, venue.id, "NEWUSD", closes[:2])      # too few bars

    body = client.get("/api/analysis/screener", headers=auth).json()
    rows = {r["symbol"]: r for r in body["rows"]}
    assert rows["EURUSD"]["status"] == "ok"
    assert rows["EURUSD"]["change_pct"] == pytest.approx(
        (1.0850 / 1.0800 - 1) * 100, abs=0.01)
    assert rows["EURUSD"]["volume_vs_avg"] > 1.0
    # insufficient history says so — it does not guess
    assert rows["NEWUSD"]["status"] == "insufficient history"

    resp = client.get("/api/analysis/screener", headers=auth,
                      params={"timeframe": "M3"})
    assert resp.status_code == 422


# -- the overview (§38.3) ----------------------------------------------------------

def test_overview_tiles_and_strength_meter(client, auth, db, user, venue):
    _seed_instrument(db, venue.id, "EURUSD", [1.0800, 1.0908], timeframe="H1")
    _seed_instrument(db, venue.id, "GBPUSD", [1.2500, 1.2750], timeframe="H1")
    _seed_instrument(db, venue.id, "USDJPy", [1.0, 1.0], timeframe="H1")  # not a USD pair shape

    body = client.get("/api/analysis/overview", headers=auth,
                      params={"timeframe": "H1", "window": 2}).json()
    tiles = {t["symbol"]: t for t in body["tiles"]}
    assert tiles["EURUSD"]["change_pct"] == pytest.approx(1.0, abs=0.01)
    assert body["refresh_seconds"] == 60              # the rhythm, stated
    assert "equal weight" in body["formula"]

    # the strength meter: EUR +1% (EURUSD up), no quote-inverted pairs here
    strength = body["strength_meter"]
    assert strength is not None
    assert strength["currencies"]["EUR"] == pytest.approx(1.0, abs=0.01)
    assert "inverted" in strength["formula"]


# -- the federation views over HTTP (§38.4, §38.5) ----------------------------------

@pytest.fixture()
def archive(db, user, venue):
    """A real Parquet archive with EURUSD/GBPUSD history."""
    from app.data import ParquetArchive

    root = tempfile.mkdtemp() + "/pq"
    arch = ParquetArchive(root)
    rng = __import__("random").Random(7)
    price = {"EURUSD": 1.0800, "GBPUSD": 1.2500}
    for i in range(60):
        for symbol in price:
            price[symbol] += rng.gauss(0, 0.001)
            ts = datetime(2026, 10, 5, tzinfo=timezone.utc) + timedelta(hours=i)
            arch.write_bars(symbol, "H1", [{
                "bar_ts": ts.isoformat(), "open": price[symbol], "high": price[symbol] + 0.001,
                "low": price[symbol] - 0.001, "close": price[symbol] + 0.0002,
                "volume": 10.0, "tick_count": 3, "formation": "live", "revision": 0}])
    return arch


@pytest.fixture()
def patched_archive(monkeypatch, archive):
    import app.api.analysis as analysis_api

    monkeypatch.setattr(analysis_api, "_archive", lambda: archive)
    return archive


def test_correlation_over_http(client, auth, patched_archive):
    body = client.get("/api/analysis/correlation", headers=auth,
                      params={"symbols": "EURUSD,GBPUSD", "timeframe": "H1"}).json()
    assert body["symbols"] == ["EURUSD", "GBPUSD"]
    matrix = body["matrix"]
    assert matrix[0][0] == 1.0
    assert matrix[0][1] == matrix[1][0]
    assert -1.0 <= matrix[0][1] <= 1.0

    resp = client.get("/api/analysis/correlation", headers=auth,
                      params={"symbols": "EURUSD", "timeframe": "M9"})
    assert resp.status_code in (404, 422)          # no archived M9 bars


def test_seasonality_over_http(client, auth, patched_archive):
    body = client.get("/api/analysis/seasonality", headers=auth,
                      params={"symbol": "EURUSD", "timeframe": "H1"}).json()
    assert body["symbol"] == "EURUSD"
    assert body["sample_bars"] >= 50               # the count is shown (§38.4)
    assert set(body["by_hour"]).issubset({str(h) for h in range(24)})


def test_volume_profile_over_http(client, auth, patched_archive):
    body = client.get("/api/analysis/volume-profile", headers=auth,
                      params={"symbol": "EURUSD", "timeframe": "H1", "bins": 12}).json()
    profile = body["profile"]
    assert len(profile) == 12
    total = sum(b["count"] for b in profile)
    assert total == 60                              # every bar binned exactly once
    assert sum(b["count"] for b in body["value_area"]) / total >= 0.70 - 1e-9
    assert body["poc"]["price_low"] <= body["poc"]["price_high"]

    # no recorded bars: honest empty, never a synthesized profile
    body = client.get("/api/analysis/volume-profile", headers=auth,
                      params={"symbol": "NOPE", "timeframe": "H1"}).json()
    assert body["profile"] == [] and "no recorded bars" in body["note"]


# -- DOM / tape honesty (§38.5, §35.3) ------------------------------------------------

def test_dom_and_tape_say_why_they_are_greyed(client, auth, db, user, venue):
    _seed_instrument(db, venue.id, "EURUSD", [1.08, 1.09])
    dom = client.get("/api/analysis/dom", headers=auth,
                     params={"symbol": "EURUSD"}).json()
    assert dom["available"] is False
    assert "depth_stream" in dom["reason"]          # the capability named

    tape = client.get("/api/analysis/tape", headers=auth,
                     params={"symbol": "EURUSD"}).json()
    assert tape["available"] is False
    assert "trade_tape" in tape["reason"]

    assert client.get("/api/analysis/dom", headers=auth,
                     params={"symbol": "NOPE"}).status_code == 404
