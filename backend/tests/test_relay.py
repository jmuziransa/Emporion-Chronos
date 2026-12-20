"""The relay end to end (Plan §48): intents through the rails, the paper
venue's simulated fills, the append-only audit chain, and the journal's
auto-feed in the same motion (§17.1's 5-second gate)."""

import time

import pytest

from app.engines.relay import (Relay, build_intent, verify_chain)
from app.models.journal import JournalEntry
from app.models.trading import Fill, KillSwitch, Order, Position
from app.venues.paper import PaperAdapter


@pytest.fixture()
def paper_venue(db):
    from app.models.trading import Venue

    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none", paper_default=True)
    db.add(v)
    db.commit()
    return v


@pytest.fixture()
def paper_account(db, user, paper_venue):
    from app.models.trading import Account

    a = Account(user_id=user.id, venue_id=paper_venue.id, label="paper-1",
                environment="paper", balance=10_000, equity=10_000,
                api_enabled=True, copying_allowed=True)
    db.add(a)
    db.commit()
    return a


@pytest.fixture()
def relay(db, hot, paper_venue):
    adapter = PaperAdapter(hot)
    return Relay(db, {"paper": adapter})


def _seed_price(hot, instrument="EURUSD", price=1.0843):
    from app.data import make_tick

    hot.push_tick(instrument, make_tick(instrument, 1_700_000_000_000,
                                        bid=price - 0.00005, ask=price + 0.00005).to_dict())


def test_market_order_fills_and_journals_end_to_end(relay, db, hot, paper_account):
    """§48.4's journey: intent -> seven rails -> dispatch -> fill -> position
    panel state -> journal write, all in the same motion."""
    _seed_price(hot)
    result = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="buy",
        type="market", quantity=1.0, surface="ticket"))
    assert result.ok, result.rail_rejection
    assert result.status == "filled"

    order = db.get(Order, result.order_id)
    assert order.status == "filled"
    fill = db.query(Fill).filter(Fill.order_id == order.id).one()
    assert fill.qty == 1.0
    # the paper venue fills at mid worse by slippage (§25.2's conservatism)
    assert fill.price > 1.0843

    position = db.query(Position).filter(Position.account_id == paper_account.id).one()
    assert position.qty == 1.0 and position.status == "open"
    assert position.truth_label == "computed"

    # §17.1: the journal auto-feeds in the same motion (the 5-second gate)
    entry = db.query(JournalEntry).filter(JournalEntry.account_id == paper_account.id).one()
    assert entry.source == "auto" and entry.instrument == "EURUSD"
    assert entry.entry_price == fill.price


def test_journal_autofeed_within_five_seconds(relay, db, hot, paper_account):
    """The Phase 1 gate, as a test: journal auto-feed within 5 s of a fill
    (§42.5) — here, the entry is written before submit() even returns."""
    _seed_price(hot)
    t0 = time.perf_counter()
    result = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="buy",
        type="market", quantity=0.5))
    elapsed = time.perf_counter() - t0
    assert result.ok
    assert elapsed < 5.0
    assert db.query(JournalEntry).count() == 1


def test_rail_rejection_names_the_rail_and_remains_visible(relay, db, paper_account):
    _seed_price(_hot(relay))
    paper_account.rails = {"allowlist": ["XAUUSD"], "max_open_positions": 5,
                           "daily_loss_limit": 0.05, "max_orders_per_day": 200}
    db.commit()
    result = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="buy",
        type="market", quantity=1.0))
    assert not result.ok
    assert result.rail_rejection.rail == "allowlist"
    order = db.get(Order, result.order_id)
    assert order.status == "rejected"
    assert "allowlist" in order.reject_reason


def _hot(relay):
    return relay.adapters["paper"].hot


def test_duplicate_intent_is_rejected_not_doubled(relay, db, hot, paper_account):
    """§48.1/§48.2: a replayed intent with the same client order id is a
    rejected duplicate, not two orders. The replay never gets a second order
    row — the unique index on client_order_id is the record-level backstop
    (§28.1) — but its intent and rail events land on the audit chain."""
    _seed_price(hot)
    intent = build_intent(account_id=paper_account.id, instrument="EURUSD",
                          side="buy", type="market", quantity=1.0)
    first = relay.submit(intent)
    assert first.ok
    second = relay.submit(intent)  # exact replay
    assert not second.ok
    assert second.rail_rejection.rail == "duplicate"
    assert db.query(Order).count() == 1  # the original only
    fills = db.query(Fill).count()
    assert fills == 1  # only ONE fill — the rails held the line
    # the replay's biography is on the audit chain
    from app.models.trading import RelayEvent

    intents = db.query(RelayEvent).filter(RelayEvent.kind == "intent").count()
    assert intents == 2


def test_kill_switch_halts_new_intents(relay, db, hot, paper_account, paper_venue):
    """D8 + §24.1: the kill switch halts new intents, survives as table
    state, and a kill-switch-on crash stays killed."""
    _seed_price(hot)
    db.add(KillSwitch(level="account", scope_id=paper_account.id,
                      stop_intents=True, reason="operator test"))
    db.commit()
    result = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="buy",
        type="market", quantity=1.0))
    assert not result.ok and result.rail_rejection.rail == "kill_switch"
    assert db.query(Fill).count() == 0


def test_limit_order_rests_then_fills_on_trade_through(relay, db, hot, paper_account):
    """§52.2's spirit in the paper venue: a limit fills only when the market
    actually trades through the level — never at touch."""
    _seed_price(hot, "EURUSD", 1.0843)
    result = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="buy",
        type="limit", quantity=1.0, limit_price=1.0800))
    assert result.ok and result.status == "working"  # mid is above the limit

    adapter = relay.adapters["paper"]
    # a tick AT the level touches; the resting order only fills on trade-through
    adapter._maybe_fill_resting("EURUSD", result.venue_order_id, 1.0800)
    assert adapter._orders[result.venue_order_id]["status"] == "working"

    # a tick BELOW trades through the limit -> the venue fills (§48.3's fill
    # arrives on the account stream; the record picks it up there)
    adapter._maybe_fill_resting("EURUSD", result.venue_order_id, 1.0790)
    assert adapter._orders[result.venue_order_id]["status"] == "filled"
    fills = [f for f in adapter.history(0) if f["venue_order_id"] == result.venue_order_id]
    assert len(fills) == 1 and fills[0]["price"] == 1.0800


def test_cancel_that_races_a_fill_reports_too_late(relay, db, hot, paper_account):
    """§48.7: the venue fills while the cancel is in flight — the fill
    stands, the cancel reports too-late-with-fill."""
    _seed_price(hot)
    intent = build_intent(account_id=paper_account.id, instrument="EURUSD",
                          side="buy", type="market", quantity=1.0)
    result = relay.submit(intent)
    adapter = relay.adapters["paper"]
    cancel = adapter.cancel_order(result.venue_order_id)
    assert not cancel["ok"] and cancel["error"] == "too-late-with-fill"


def test_positions_and_close_all(relay, db, hot, paper_account):
    _seed_price(hot)
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=1.0))
    adapter = relay.adapters["paper"]
    positions = adapter.positions()
    assert len(positions) == 1 and positions[0]["qty"] == 1.0
    close = adapter.close_position("EURUSD")
    assert close["ok"]
    assert adapter.positions() == []


def test_one_journal_row_per_position_and_it_closes_with_a_realized_pnl(relay, db, hot,
                                                                     paper_account):
    """§17.1's accounting, end to end: an entry opens a journal row, the exit
    closes it with a realized number, and the account's balance moves.

    Before this, every fill wrote its own row with ``pnl=None`` and nothing
    ever closed one — which is why Insights, the tax export, the portfolio
    view and the certificates all read zero on a working platform.
    """
    _seed_price(hot, price=1.0900)
    opened = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="buy",
        type="market", quantity=1.0))
    assert opened.ok and opened.status == "filled"

    entry = db.query(JournalEntry).one()
    assert entry.exit_price is None and entry.pnl is None
    position = db.query(Position).one()
    assert position.status == "open" and position.opened_at is not None

    _seed_price(hot, price=1.1000)                       # the market moves up
    closed = relay.submit(build_intent(
        account_id=paper_account.id, instrument="EURUSD", side="sell",
        type="market", quantity=1.0))
    assert closed.ok and closed.status == "filled"
    db.commit()

    # still one row: the lifecycle, not the fills
    entry = db.query(JournalEntry).one()
    assert entry.exit_price == pytest.approx(1.09995, abs=1e-4)
    assert entry.pnl == pytest.approx((1.09995 - 1.09005) * 100_000, rel=0.01)
    assert entry.qty == 1.0

    position = db.query(Position).one()
    assert position.status == "closed" and position.qty == 0.0
    assert position.closed_at is not None

    db.refresh(paper_account)
    assert paper_account.balance > 10_000            # the realized profit landed


def test_an_add_averages_the_entry_and_keeps_one_row(relay, db, hot, paper_account):
    _seed_price(hot, price=1.0900)
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=1.0))
    _seed_price(hot, price=1.1000)
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=3.0))
    db.commit()

    assert db.query(JournalEntry).count() == 1
    entry = db.query(JournalEntry).one()
    position = db.query(Position).one()
    assert entry.qty == 4.0
    assert entry.entry_price == pytest.approx(position.avg_price, rel=1e-6)
    assert 1.0900 < entry.entry_price < 1.1000       # averaged, not replaced


def test_the_day_start_equity_anchor_is_a_row_not_live_equity(relay, db, hot, paper_account):
    """§24.1's daily-loss rail needs yesterday's close, not the number the rail
    is about to change."""
    from app.core.bootstrap import utc_today
    from app.models.trading import EquityAnchor

    _seed_price(hot, price=1.0900)
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=1.0))
    db.commit()
    anchor = db.query(EquityAnchor).filter(EquityAnchor.account_id == paper_account.id).one()
    assert anchor.day == utc_today()
    assert anchor.equity == pytest.approx(10_000.0, rel=0.01)


def test_audit_chain_verifies_and_tampering_breaks_it(relay, db, hot, paper_account):
    """§23.4/§31: the chain walks and re-hashes; an edit breaks it visibly."""
    _seed_price(hot)
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=1.0))
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=0.5))
    ok = verify_chain(db)
    assert ok["ok"] and ok["events"] >= 6  # 2x (intent + rail + dispatch + fill)

    # tamper: edit an event's payload
    from app.models.trading import RelayEvent

    event = db.query(RelayEvent).filter(RelayEvent.kind == "fill").first()
    event.payload = {"tampered": True}
    db.commit()
    broken = verify_chain(db)
    assert not broken["ok"] and broken["reason"] == "chained_hash mismatch"


def test_audit_chain_anchor(relay, db, hot, paper_account):
    from app.engines.relay.audit import head_anchor

    _seed_price(hot)
    relay.submit(build_intent(account_id=paper_account.id, instrument="EURUSD",
                              side="buy", type="market", quantity=1.0))
    anchor = head_anchor(db)
    assert anchor["height"] >= 4
    assert len(anchor["head"]) == 64
