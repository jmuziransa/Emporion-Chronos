"""Marketplace engine tests — listing CRUD, subscriptions, verify, leaderboard."""
from __future__ import annotations

import pytest

from app.database import Database, new_id, now
from app.events import EventBus
from app.engines.marketplace import leaderboard
from app.engines.marketplace.service import MarketplaceEngine


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "mkt.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def engine(db, bus):
    return MarketplaceEngine(db, bus, {}, None, hub=None)


@pytest.fixture()
def seller():
    return new_id()


@pytest.fixture()
def buyer():
    return new_id()


# ---------------------------------------------------------------- CRUD
def test_create_and_get_listing(engine, seller):
    listing = engine.create_listing(seller, "Alpha Momentum", "trend follower",
                                    kind="strategy", ref_id="strat-1")
    assert listing["title"] == "Alpha Momentum"
    assert listing["kind"] == "strategy" and listing["ref_id"] == "strat-1"
    assert listing["verified"] is False and listing["active"] is True
    assert listing["price_monthly"] == 0.0 and listing["revenue"] == 0.0
    got = engine.get_listing(listing["id"])
    assert got["id"] == listing["id"] and got["subscribers"] == 0


def test_create_listing_validates_kind_and_title(engine, seller):
    with pytest.raises(ValueError):
        engine.create_listing(seller, "Bad kind", kind="options")
    with pytest.raises(ValueError):
        engine.create_listing(seller, "   ", kind="strategy")


def test_list_and_filter_listings(engine, seller):
    engine.create_listing(seller, "S1", kind="strategy")
    engine.create_listing(seller, "N1", kind="signals")
    engine.create_listing(new_id(), "C1", kind="copier")
    assert len(engine.list_listings()) == 3
    assert len(engine.list_listings(kind="signals")) == 1
    assert len(engine.list_listings(seller_id=seller)) == 2


def test_update_listing_fields(engine, seller):
    listing = engine.create_listing(seller, "Old", kind="strategy")
    upd = engine.update_listing(listing["id"], title="New",
                                description="better", active=False)
    assert upd["title"] == "New" and upd["description"] == "better"
    assert upd["active"] is False
    assert engine.update_listing("missing-id", title="x") is None


def test_delete_listing_removes_subscription_rows(engine, seller, buyer):
    listing = engine.create_listing(seller, "Temp", kind="agent")
    engine.subscribe(listing["id"], buyer)
    res = engine.delete_listing(listing["id"])
    assert res["ok"] is True
    assert engine.get_listing(listing["id"]) is None
    assert engine.subscriptions(buyer) == []


# ---------------------------------------------------------------- subscribe
def test_subscribe_and_duplicate_handling(engine, seller, buyer):
    listing = engine.create_listing(seller, "Alpha", kind="strategy")
    first = engine.subscribe(listing["id"], buyer)
    assert first["ok"] is True and first["already_subscribed"] is False
    dup = engine.subscribe(listing["id"], buyer)
    assert dup["ok"] is True and dup["already_subscribed"] is True
    rows = engine.db.query(
        "SELECT * FROM marketplace_subs WHERE listing_id=? AND user_id=?",
        (listing["id"], buyer))
    assert len(rows) == 1
    assert rows[0]["status"] == "active" and rows[0]["fee_paid"] == 0.0


def test_cannot_subscribe_own_listing(engine, seller):
    listing = engine.create_listing(seller, "Self serve", kind="copier")
    res = engine.subscribe(listing["id"], seller)
    assert res["ok"] is False
    assert "own" in res["reason"]
    assert engine.db.one("SELECT COUNT(*) AS n FROM marketplace_subs")["n"] == 0


def test_subscribe_missing_listing(engine, buyer):
    res = engine.subscribe("nope", buyer)
    assert res["ok"] is False and "not found" in res["reason"]


def test_unsubscribe_idempotent(engine, seller, buyer):
    listing = engine.create_listing(seller, "Alpha", kind="strategy")
    engine.subscribe(listing["id"], buyer)
    assert engine.unsubscribe(listing["id"], buyer)["ok"] is True
    again = engine.unsubscribe(listing["id"], buyer)
    assert again["ok"] is True and again["already_unsubscribed"] is True
    never = engine.unsubscribe(listing["id"], new_id())
    assert never["ok"] is False


def test_subscribe_emits_event_and_counts(engine, db, seller, buyer):
    listing = engine.create_listing(seller, "Alpha", kind="strategy")
    engine.subscribe(listing["id"], buyer)
    engine.subscribe(listing["id"], new_id())
    evt = db.one("SELECT * FROM events WHERE type='marketplace.subscribe'")
    assert evt is not None
    got = engine.get_listing(listing["id"])
    assert got["subscribers"] == 2
    assert len(engine.subscriptions(buyer)) == 1
    assert engine.subscriptions(buyer)[0]["listing_title"] == "Alpha"


# ---------------------------------------------------------------- verify
def test_verify_sets_stats_and_flag(engine, seller):
    listing = engine.create_listing(seller, "Alpha", kind="strategy")
    res = engine.verify(listing["id"])
    assert res["ok"] is True and res["verified"] is True
    stats = res["stats"]
    assert {"win_rate", "sharpe", "max_dd", "months_tracked", "roi"} <= set(stats)
    assert stats["revenue"] == 0.0
    assert 0.0 <= stats["win_rate"] <= 1.0 and stats["sharpe"] > 0
    got = engine.get_listing(listing["id"])
    assert got["verified"] is True and got["stats"]["sharpe"] == stats["sharpe"]
    # deterministic: same listing -> same stats
    assert leaderboard.derived_stats(listing["id"])["sharpe"] == stats["sharpe"]
    assert engine.verify("missing")["ok"] is False


def test_verify_uses_journal_when_available(engine, db, seller):
    for i, pnl in enumerate([80.0, 40.0, -30.0, 60.0, 25.0, -10.0]):
        db.execute(
            "INSERT INTO journal_entries(id,user_id,symbol,side,pnl,closed_at,"
            "tags,source,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (new_id(), seller, "EURUSD", "buy", pnl,
             f"2026-0{1 + i}-15T10:00:00+00:00", "[]", "deal", now()))
    listing = engine.create_listing(seller, "Journaled", kind="strategy")
    stats = engine.verify(listing["id"])["stats"]
    assert stats["win_rate"] == round(4 / 6, 4)
    assert stats["months_tracked"] == 6
    assert stats["roi"] == round(165.0 / 10_000.0, 4)


# ---------------------------------------------------------------- leaderboard
def test_leaderboard_sorted_by_sharpe(engine, seller):
    ids = [engine.create_listing(new_id(), f"L{i}", kind="strategy")["id"]
           for i in range(5)]
    for lid in ids:
        engine.verify(lid)
    board = engine.leaderboard()
    assert len(board) == 5
    sharpes = [e["sharpe"] for e in board]
    assert sharpes == sorted(sharpes, reverse=True)
    entry = board[0]
    assert {"listing_id", "title", "kind", "roi", "sharpe", "sortino",
            "max_dd", "profit_factor", "months", "verified",
            "subscribers"} <= set(entry)
    assert entry["verified"] is True


def test_leaderboard_scope_filter(engine, seller):
    engine.create_listing(seller, "A", kind="strategy")
    engine.create_listing(seller, "B", kind="signals")
    engine.create_listing(seller, "C", kind="copier")
    assert {e["kind"] for e in engine.leaderboard("signals")} == {"signals"}
    assert len(engine.leaderboard("all")) == 3
    assert len(engine.leaderboard()) == 3


async def test_run_cycle_and_status(engine):
    out = await engine.run_cycle()
    assert out["ok"] is True
    st = engine.status()
    assert st["engine"] == "marketplace" and st["revenue"] == 0.0
