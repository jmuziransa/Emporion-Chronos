"""The bar-replay engine (Plan §54.1, §36.7) — the practice environment's
honesty rules, probed like an adversary: hide-forward enforced
server-side, fills only on the next revealed bar (trade-through for
limits), the same rails and cost model, the replay flag on every journal
entry, and the 100 ms step budget."""

import time

import pytest
from fastapi.testclient import TestClient

from app.engines.backtest import CostModel
from app.engines.replay import ReplayEngine
from app.main import app
from app.models.journal import JournalEntry
from app.models.market import Bar, Instrument
from app.models.practice import ReplaySession
from app.models.trading import Account, Fill, Order, Venue


@pytest.fixture()
def bars(db):
    """A crafted M1 series in the record: known OHLC so the fill tests can
    assert exact prices. Bar i: open=1.0800+i*0.0010, +-0.0005 range,
    except bar 4 dips below bar 2's low (for the trade-through test)."""
    from app.data.rollup import ClosedBar
    from datetime import datetime, timedelta, timezone

    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.flush()
    from app.data.registry import InstrumentRegistry

    instrument, err = InstrumentRegistry(db).propose(
        venue.id, "EURUSD", symbol="EURUSD", kind="forex",
        units_per_lot=100_000.0, lot_step=0.01)
    assert err is None
    db.commit()

    t0 = datetime(2026, 10, 5, 9, 0, tzinfo=timezone.utc)
    import tempfile

    from app.data import IngestionPipeline
    from app.core.hotstore import get_hotstore

    pipe = IngestionPipeline(db, get_hotstore(), archive_root=tempfile.mkdtemp() + "/pq")
    pipe.register_instrument(instrument)
    for i in range(8):
        op = 1.0800 + i * 0.0010
        low = 1.0795 if i == 4 else op - 0.0005     # bar 4 dives below bar 1's low
        pipe.persist_closed([ClosedBar(
            instrument="EURUSD", timeframe="M1", bar_ts=t0 + timedelta(minutes=i),
            open=op, high=op + 0.0005, low=low, close=op + 0.0002, volume=10.0)])
    db.commit()
    return db.query(Bar).order_by(Bar.bar_ts).all()


@pytest.fixture()
def engine():
    return ReplayEngine()


@pytest.fixture()
def session(db, user, bars):
    return engine_of(db).create_session(db, user.id, "EURUSD", "M1")


def engine_of(db):
    return ReplayEngine()


def _bars_out(db, sess):
    return engine_of(db).visible(db, sess)["bars"]


# -- the hide-forward rule, probed --------------------------------------------

def test_hide_forward_enforced_server_side(db, user, session):
    """The client cannot look ahead even if it tries: the server returns
    nothing beyond the cursor, at any cursor position."""
    e = engine_of(db)
    view = e.visible(db, session)
    assert len(view["bars"]) == 1 and view["cursor"] == 0

    e.step(db, session, 3)
    view = e.visible(db, session)
    assert view["cursor"] == 3 and len(view["bars"]) == 4

    # the fifth bar exists in the record — and never in the session's view
    all_bars = db.query(Bar).order_by(Bar.bar_ts).all()
    fifth_ts = int(all_bars[4].bar_ts.timestamp() * 1000)
    assert all(b["time"] <= all_bars[3].bar_ts.timestamp() * 1000 for b in view["bars"])
    assert fifth_ts > max(b["time"] for b in view["bars"])


def test_market_order_rests_then_fills_at_next_open(db, user, session):
    """§54.1: the order rests until the stream advances; the fill is the
    NEXT bar's open worsened by slippage — never the close that produced
    the decision, never the current bar."""
    e = engine_of(db)
    result = e.place_order(db, session, side="buy", type_="market", quantity=0.5)
    assert result["ok"] and result["status"] == "working"
    assert db.query(Fill).count() == 0            # resting, not peeked

    report = e.step(db, session, 1)
    assert len(report.fills) == 1
    fill = report.fills[0]
    slip = CostModel().slippage_ticks * CostModel().tick_size
    expected = 1.0810 + slip                       # bars[1].open + slippage
    assert fill["price"] == pytest.approx(expected)
    assert fill["truth_label"] == "simulated"      # §55.6: practice is simulated

    order = db.query(Order).filter(Order.surface == "replay").one()
    assert order.status == "filled"


def test_limit_fills_only_on_trade_through(db, user, session):
    """§52.2's conservatism, applied to practice: a buy limit at the bar's
    low TOUCHES but does not trade through — no fill; the later bar that
    trades through fills at the limit price."""
    e = engine_of(db)
    # bar 1's low is 1.0805: a buy limit AT the low touches, not through
    result = e.place_order(db, session, side="buy", type_="limit",
                           quantity=0.5, limit_price=1.0805)
    assert result["ok"]

    report = e.step(db, session, 3)                # reveals bars 1..3 — touch, no fill
    assert report.fills == []
    assert len(session.pending) == 1

    report = e.step(db, session, 1)                # bar 4 dives to 1.0795 < 1.0805
    assert len(report.fills) == 1
    assert report.fills[0]["price"] == pytest.approx(1.0805)   # the limit price


def test_the_same_rails_gate_practice(db, user, session):
    """§54.2: a replay account that breaches a rail is stopped in
    practice exactly as it would be live — §48.9's shape, same verdict."""
    account = db.get(Account, session.account_id)
    account.rails = {"allowlist": [], "max_open_positions": 0,
                     "daily_loss_limit": 0.05, "max_orders_per_day": 200}
    db.commit()

    result = engine_of(db).place_order(db, session, side="buy", quantity=0.5)
    assert not result["ok"]
    assert result["rail"] == "position_cap" and result["remedy"]
    # §48.8's biography: the rejection is recorded, not discarded
    rejected = db.query(Order).filter(Order.surface == "replay").one()
    assert rejected.status == "rejected"
    assert db.query(Fill).count() == 0


def test_jump_settles_the_crossed_bars(db, user, session):
    """Jump-to-date does not pause history: pending orders settle against
    every bar crossed, in order."""
    e = engine_of(db)
    e.place_order(db, session, side="buy", type_="market", quantity=0.5)
    bars = db.query(Bar).order_by(Bar.bar_ts).all()
    ts_ms = int(bars[3].bar_ts.timestamp() * 1000)

    report = e.jump(db, session, ts_ms)
    assert report.cursor == 3
    assert len(report.fills) == 1
    slip = CostModel().slippage_ticks * CostModel().tick_size
    assert report.fills[0]["price"] == pytest.approx(bars[1].open + slip)


def test_journal_entries_are_replay_flagged(db, user, session):
    """§54.1: practice trades journal with the replay flag set — honest
    review without ever confusing it with performance."""
    e = engine_of(db)
    e.place_order(db, session, side="buy", type_="market", quantity=0.5)
    e.step(db, session, 1)
    db.commit()

    entries = db.query(JournalEntry).filter(
        JournalEntry.account_id == session.account_id).all()
    assert entries and all(entry.replay for entry in entries)


def test_session_reopens_from_table_state(db, user, session):
    """A fresh engine over the same tables resumes at the cursor with the
    pending queue intact — practice survives restarts."""
    e = engine_of(db)
    # a resting limit (below every bar in the range) keeps the queue alive
    e.place_order(db, session, side="buy", type_="limit",
                  quantity=0.5, limit_price=1.0700)
    e.step(db, session, 2)

    fresh = ReplayEngine()
    row = db.get(ReplaySession, session.id)
    assert row.cursor == 2 and len(row.pending) == 1
    view = fresh.visible(db, row)
    assert view["cursor"] == 2 and len(view["bars"]) == 3


def test_step_stays_far_under_the_100ms_budget(db, user, session):
    """Table 11: 100 ms per step is the CLIENT budget; the engine stays
    far under it so the rendering owns the whole budget."""
    e = engine_of(db)
    started = time.perf_counter()
    for _ in range(10):
        e.step(db, session, 1)
    elapsed = (time.perf_counter() - started) / 10
    assert elapsed < 0.1
    assert session.cursor == 10 or session.cursor == session.total_bars - 1


# -- over HTTP ---------------------------------------------------------------

@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_replay_api_end_to_end(client, auth, db, user, bars):
    resp = client.post("/api/replay/sessions", headers=auth,
                       json={"symbol": "EURUSD", "timeframe": "M1"})
    assert resp.status_code == 201, resp.text
    session_id = resp.json()["session_id"]
    assert resp.json()["first_bars"][-1]["close"] == pytest.approx(1.0802)

    # hide-forward over HTTP
    resp = client.get(f"/api/replay/sessions/{session_id}/bars", headers=auth).json()
    assert resp["cursor"] == 0 and len(resp["bars"]) == 1

    # the ticket against history
    resp = client.post(f"/api/replay/sessions/{session_id}/orders", headers=auth,
                       json={"side": "buy", "type": "market", "quantity": 0.5})
    assert resp.status_code == 200 and resp.json()["status"] == "working"

    resp = client.post(f"/api/replay/sessions/{session_id}/step", headers=auth,
                       json={"n": 2}).json()
    assert resp["cursor"] == 2 and len(resp["fills"]) == 1
    assert resp["fills"][0]["truth_label"] == "simulated"

    resp = client.post(f"/api/replay/sessions/{session_id}/play", headers=auth,
                       json={"speed": 4.0})
    assert resp.json()["state"] == "playing"

    journal = client.get(f"/api/replay/sessions/{session_id}/journal", headers=auth).json()
    assert journal and journal[0]["replay"] is True

    # §54.1: practice entries are listed with the replay flag set — visible,
    # reviewable, and never confusable with performance (never hidden either)
    resp = client.get("/api/journal", headers=auth).json()
    replay_rows = [e for e in resp if e.get("replay")]
    assert replay_rows, "the replay entry is listed, flagged, not hidden"


def test_replay_rejects_unknown_symbols_and_ranges(client, auth, db, user, bars):
    resp = client.post("/api/replay/sessions", headers=auth,
                       json={"symbol": "NOPE", "timeframe": "M1"})
    assert resp.status_code == 422
    resp = client.post("/api/replay/sessions", headers=auth,
                       json={"symbol": "EURUSD", "timeframe": "M3"})
    assert resp.status_code == 422
