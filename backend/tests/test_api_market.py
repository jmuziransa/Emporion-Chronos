"""The market API (§35's read path): instruments, bars, quotes — the
watchlist's and chart's honest sources."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def market(db, user, hot):
    """A registered EURUSD with some closed bars in the hot store."""
    from app.data import IngestionPipeline
    from app.data.registry import InstrumentRegistry
    from app.models.trading import Venue

    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.flush()
    row, err = InstrumentRegistry(db).propose(
        venue.id, "EURUSD", symbol="EURUSD", kind="forex",
        units_per_lot=100_000.0, lot_step=0.01)
    assert err is None
    db.commit()

    import tempfile

    pipe = IngestionPipeline(db, hot, archive_root=tempfile.mkdtemp() + "/pq")
    pipe.register_instrument(row)

    from app.data import bar_start_ms, make_tick

    t0 = bar_start_ms(1_700_000_000_000, 60_000)
    for i in range(5):
        ts = t0 + i * 61_000
        price = 1.0840 + i * 0.0005
        pipe.ingest_raw("EURUSD", ts, bid=price - 0.00005, ask=price + 0.00005,
                        volume=2.0, connection_id="paper-1")
    hot.push_tick("EURUSD", make_tick("EURUSD", t0 + 400_000,
                                      bid=1.0862, ask=1.0864).to_dict())
    return row


def test_instruments_list(client, auth, market):
    rows = client.get("/api/market/instruments", headers=auth).json()
    assert [r["symbol"] for r in rows] == ["EURUSD"]
    assert rows[0]["kind"] == "forex" and rows[0]["quality_state"] == "healthy"


def test_bars_serve_the_chart_shape(client, auth, market):
    resp = client.get("/api/market/bars", headers=auth,
                      params={"symbol": "EURUSD", "timeframe": "M1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "EURUSD" and body["timeframe"] == "M1"
    assert body["count"] >= 1
    bar = body["bars"][0]
    assert {"time", "open", "high", "low", "close", "volume"} <= set(bar)
    assert all(isinstance(bar[k], (int, float)) for k in
               ("time", "open", "high", "low", "close", "volume"))


def test_bars_reject_unknown_timeframe_and_symbol(client, auth, market):
    resp = client.get("/api/market/bars", headers=auth,
                      params={"symbol": "EURUSD", "timeframe": "M3"})
    assert resp.status_code == 422
    # unknown symbol with an empty hot store: 404 from the record lookup
    resp = client.get("/api/market/bars", headers=auth,
                      params={"symbol": "NOPE", "timeframe": "M1"})
    assert resp.status_code == 404


def test_quotes_read_the_ring_and_mark_staleness(client, auth, market):
    rows = client.get("/api/market/quotes", headers=auth,
                      params={"symbols": "EURUSD,XAUUSD"}).json()
    by_symbol = {r["symbol"]: r for r in rows}
    assert by_symbol["EURUSD"]["mid"] == 1.0863
    assert by_symbol["EURUSD"]["stale"] is False
    assert by_symbol["XAUUSD"]["stale"] is True and by_symbol["XAUUSD"]["mid"] is None
