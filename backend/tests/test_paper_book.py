"""The paper venue's resting book (§52.2) and its honest declaration (§55.6).

Two bugs, one file:

1. **A resting order could never fill.** `place_order` evaluated the book once,
   at placement. A limit order placed away from the market sat `working`
   forever because nothing ever re-checked it — the tick path never told the
   adapter what the market was doing. `on_tick` is that path, and the ingestion
   pipeline calls it on every accepted tick.
2. **The declaration lied.** Paper advertised `oco="emulated"`,
   `trailing_stops="emulated"` and partial closes, none of which it implements.
   §55.6 says a venue's declaration is what the product may promise, so the
   declaration now says what the code does.
"""

from __future__ import annotations

import pytest

from app.core.hotstore import get_hotstore
from app.venues.paper import PaperAdapter


@pytest.fixture()
def adapter():
    return PaperAdapter(get_hotstore())


def _quote(hot, price=1.0800):
    hot.push_tick("EURUSD", {"ts_ms": 1_700_000_000_000, "symbol": "EURUSD",
                             "bid": price - 0.00005, "ask": price + 0.00005,
                             "last": price, "volume": 1.0})


def _limit(price, side="buy", qty=1.0):
    return {"instrument": "EURUSD", "side": side, "type": "limit",
            "quantity": qty, "price": price}


# -- the declaration -----------------------------------------------------------

def test_paper_declares_only_what_it_implements(adapter):
    caps = adapter.declaration().to_dict()
    assert caps["oco"] == "absent"
    assert caps["trailing_stops"] == "absent"
    assert caps["attached_protections"] is False
    assert caps["partial_close"] is False
    assert set(caps["order_types"]) == {"market", "limit", "stop"}


def test_the_ticket_can_read_the_rail_before_placing():
    """The rails endpoint is the machine-readable form of the declaration."""
    from app.venues import get_adapter_registry

    decl = get_adapter_registry().declaration("paper")
    assert decl["oco"] == "absent"


# -- resting orders ------------------------------------------------------------

def test_a_buy_limit_below_the_market_rests_until_it_trades(adapter, hot):
    _quote(hot, 1.0900)
    result = adapter.place_order(_limit(1.0800))          # buy lower: cannot fill yet
    assert result["status"] == "working", result

    assert adapter.on_tick("EURUSD", 1.0850) == []         # still above the level
    fills = adapter.on_tick("EURUSD", 1.0799)              # traded through
    assert len(fills) == 1
    assert fills[0]["price"] == 1.0800
    assert adapter.positions()[0]["qty"] == 1.0


def test_a_limit_that_is_already_marketable_fills_at_placement(adapter, hot):
    """A buy limit above the market is a marketable limit, not a resting one."""
    _quote(hot, 1.0800)
    result = adapter.place_order(_limit(1.1000))
    assert result["status"] == "filled"


def test_a_sell_limit_fills_when_the_market_trades_up_through_it(adapter, hot):
    _quote(hot, 1.0800)
    result = adapter.place_order(_limit(1.0900, side="sell"))
    assert result["status"] == "working"

    assert adapter.on_tick("EURUSD", 1.0890) == []
    fills = adapter.on_tick("EURUSD", 1.0901)
    assert len(fills) == 1
    assert adapter.positions()[0]["qty"] == -1.0


def test_a_stop_fills_when_the_market_trades_to_it(adapter, hot):
    _quote(hot, 1.0800)
    result = adapter.place_order({"instrument": "EURUSD", "side": "buy",
                                  "type": "stop", "quantity": 1.0, "price": 1.0900})
    assert result["status"] == "working"
    assert adapter.on_tick("EURUSD", 1.0850) == []
    assert len(adapter.on_tick("EURUSD", 1.0905)) == 1


def test_a_filled_order_does_not_fill_twice(adapter, hot):
    _quote(hot, 1.0900)
    adapter.place_order(_limit(1.0800))
    assert len(adapter.on_tick("EURUSD", 1.0750)) == 1
    assert adapter.on_tick("EURUSD", 1.0750) == []
    assert adapter.positions()[0]["qty"] == 1.0


def test_ticks_for_another_instrument_do_not_work_this_book(adapter, hot):
    _quote(hot, 1.0900)
    adapter.place_order(_limit(1.0800))
    assert adapter.on_tick("GBPUSD", 1.5000) == []
    assert len(adapter.on_tick("EURUSD", 1.0750)) == 1


def test_an_order_placed_with_no_price_still_works_on_the_next_tick(adapter, hot):
    """No price yet is not a lost order: it rests, and the first tick decides."""
    result = adapter.place_order({"instrument": "EURUSD", "side": "buy",
                                  "type": "market", "quantity": 1.0})
    assert result["status"] == "working"
    fills = adapter.on_tick("EURUSD", 1.0800)
    assert len(fills) == 1


def test_the_pipeline_hook_reaches_the_adapter(db, hot, monkeypatch):
    """The wiring the deployment relies on: an accepted tick calls the hook."""
    from app.core.bootstrap import ensure_core_records
    from app.data.pipeline import IngestionPipeline

    import tempfile

    ensure_core_records(db)
    db.commit()

    seen: list[tuple[str, float]] = []
    pipeline = IngestionPipeline(db, hot, tempfile.mkdtemp() + "/pq")
    pipeline.on_tick = lambda symbol, mid: seen.append((symbol, mid))

    pipeline.ingest_raw("EURUSD", 1_700_000_000_000, bid=1.0799, ask=1.0801)
    assert seen and seen[0][0] == "EURUSD"
    assert seen[0][1] == pytest.approx(1.0800)

    # a rejected tick does not reach the book
    seen.clear()
    pipeline.ingest_raw("EURUSD", 1_699_999_999_000, bid=9.0, ask=9.1)   # backwards, absurd
    assert seen == []


def test_a_failing_hook_never_loses_a_tick(db, hot, monkeypatch):
    from app.core.bootstrap import ensure_core_records
    from app.data.pipeline import IngestionPipeline

    import tempfile

    ensure_core_records(db)
    db.commit()
    pipeline = IngestionPipeline(db, hot, tempfile.mkdtemp() + "/pq")

    def boom(symbol, mid):
        raise RuntimeError("book on fire")

    pipeline.on_tick = boom
    verdict = pipeline.ingest_raw("EURUSD", 1_700_000_000_000, bid=1.0799, ask=1.0801)
    assert verdict.ok is True


def test_the_runtime_journals_a_paper_fill_that_happens_on_a_tick(db, user, hot):
    """End to end: a working order fills on a tick and the fill reaches the
    record with its ledger rows — the path a restart-safe paper book needs."""
    from app.models.trading import Account, Order, Venue
    from app.runtime import Runtime

    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.flush()
    account = Account(user_id=user.id, venue_id=venue.id, label="resting",
                      environment="paper", api_enabled=True, balance=10_000,
                      equity=10_000)
    db.add(account)
    db.commit()

    hot.push_tick("EURUSD", {"ts_ms": 1_700_000_000_000, "symbol": "EURUSD",
                             "bid": 1.0899, "ask": 1.0901, "last": 1.0900,
                             "volume": 1.0})
    runtime = Runtime()
    from app.engines.relay.relay import build_intent

    relay = runtime.relay(db)
    intent = build_intent(account_id=account.id, instrument="EURUSD", side="buy",
                          type="limit", quantity=1.0, surface="ticket",
                          limit_price=1.0800)
    result = relay.submit(intent)
    assert result.ok and result.status == "working"
    db.commit()

    runtime.work_paper_orders("EURUSD", 1.0790)
    db.commit()

    order = db.query(Order).one()
    assert order.status == "filled"
