"""The reconciliation cycle (Plan §24.2, §55.1) — venue truth pulled on a
heartbeat, the platform corrected toward it one-directionally, every
correction labeled and on the audit chain, and §62's disagreement metric
computed from the tables so a restart cannot forget it."""

import pytest

from app.engines.reconciliation import ReconciliationEngine
from app.engines.relay import verify_chain
from app.engines.relay.relay import build_intent
from app.models.trading import Position, ReconciliationEvent
from app.runtime import Runtime


@pytest.fixture()
def paper_venue(db):
    from app.models.trading import Venue

    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none", paper_default=True)
    db.add(v)
    db.commit()
    return v


@pytest.fixture()
def account(db, user, paper_venue):
    from app.models.trading import Account

    a = Account(user_id=user.id, venue_id=paper_venue.id, label="recon-1",
                environment="paper", balance=10_000, equity=10_000,
                api_enabled=True, copying_allowed=True)
    db.add(a)
    db.commit()
    return a


@pytest.fixture()
def runtime():
    return Runtime()


@pytest.fixture()
def relay(runtime, db):
    return runtime.relay(db)


@pytest.fixture()
def empty_venue_book(monkeypatch):
    """A venue whose own book genuinely lacks the platform's position.

    The paper adapter is now hydrated from the record, so a *paper* position the
    venue never filled cannot exist as far as the adapter is concerned. These
    tests are about the correction direction, not about hospitality: patch the
    hydration so the venue answers "flat", which is the case being corrected.
    """
    from app import runtime as runtime_mod

    def _no_positions(self, db, account_id):
        return []

    def _no_orders(self, db, account_id):
        return []

    monkeypatch.setattr(runtime_mod.Runtime, "_position_rows", _no_positions)
    monkeypatch.setattr(runtime_mod.Runtime, "_working_order_rows", _no_orders)
    rt = runtime_mod.get_runtime()
    if hasattr(rt, "_adapters"):
        rt._adapters.clear()
    return True


@pytest.fixture()
def engine(runtime):
    return ReconciliationEngine(runtime)


def _seed_price(hot, instrument="EURUSD", price=1.0843):
    from app.data import make_tick

    hot.push_tick(instrument, make_tick(instrument, 1_700_000_000_000,
                                        bid=price - 0.00005, ask=price + 0.00005).to_dict())


def _buy(relay, account, qty=1.0, instrument="EURUSD"):
    return relay.submit(build_intent(
        account_id=account.id, instrument=instrument, side="buy",
        type="market", quantity=qty, surface="ticket"))


def test_clean_cycle_records_no_divergence(db, hot, relay, engine, account):
    _seed_price(hot)
    assert _buy(relay, account).ok

    result = engine.reconcile_account(db, account)
    db.commit()

    assert result == {"disagree": False, "positions_corrected": 0,
                      "positions_closed": 0, "venue_label": "simulated"}
    event = db.query(ReconciliationEvent).one()
    assert event.disagree is False and event.divergences == []
    # the venue's word still carries its label (§55.6): computed -> simulated
    position = db.query(Position).one()
    assert position.truth_label == "simulated"


def test_venue_truth_wins_one_directionally(db, hot, relay, engine, account):
    """A drifted platform position is corrected toward the venue — never the
    reverse — and the correction is on the audit chain with both numbers."""
    _seed_price(hot)
    assert _buy(relay, account, qty=1.0).ok

    # the platform's record drifts (as if a fill was missed client-side)
    position = db.query(Position).one()
    position.qty = 5.0
    db.commit()

    result = engine.reconcile_account(db, account)
    db.commit()
    assert result["disagree"] is True and result["positions_corrected"] == 1

    position = db.query(Position).one()
    assert position.qty == 1.0                    # venue truth won
    assert position.truth_label == "simulated"    # with the venue's label

    event = db.query(ReconciliationEvent).one()
    d = event.divergences[0]
    assert d == {"kind": "position", "instrument": "EURUSD", "platform": 5.0,
                 "venue": 1.0, "action": "correct", "label": "simulated"}

    # the correction is on the hash-chained audit chain, and the chain holds
    assert verify_chain(db)
    corrections = [e for e in db.query(__import__("app.models.trading",
                                                  fromlist=["RelayEvent"]).RelayEvent).all()
                   if e.kind == "correction"]
    assert corrections and corrections[0].payload["platform"] == 5.0


def test_platform_only_position_closes_to_venue(db, hot, engine, account, empty_venue_book,
                                                runtime):
    """The venue does not have the position, so the platform does not either:
    one-directional means flat-on-the-venue wins."""
    _seed_price(hot)
    db.add(Position(account_id=account.id, instrument="GBPUSD", qty=2.0,
                    avg_price=1.26, status="open", truth_label="computed"))
    db.commit()

    result = engine.reconcile_account(db, account)
    db.commit()
    assert result["positions_closed"] == 1 and result["disagree"] is True
    position = db.query(Position).one()
    assert position.status == "closed" and position.qty == 0.0


def test_missing_position_is_created_from_venue_truth(db, hot, relay, engine, account):
    """The venue has a position the platform never saw (a fill that happened
    while we were down) — reconciliation creates it with the venue's label."""
    _seed_price(hot)
    assert _buy(relay, account, qty=0.5).ok
    # the platform "missed" it: the row disappears
    db.query(Position).delete()
    db.commit()

    result = engine.reconcile_account(db, account)
    db.commit()
    assert result["positions_corrected"] == 1
    position = db.query(Position).one()
    assert position.qty == 0.5 and position.truth_label == "simulated"


def test_disagreement_metric_computed_from_tables(db, hot, relay, engine, account):
    """§62's metric: divergence over all recorded cycles — from the
    reconciliation_events rows, not an in-memory counter."""
    _seed_price(hot)

    # one divergent cycle
    db.add(Position(account_id=account.id, instrument="GBPUSD", qty=2.0,
                    avg_price=1.26, status="open", truth_label="computed"))
    db.commit()
    engine.reconcile_account(db, account)
    db.commit()

    # then a clean cycle
    db.query(Position).filter(Position.instrument == "GBPUSD").delete()
    db.commit()
    _buy(relay, account)
    engine.reconcile_account(db, account)
    db.commit()

    metric = engine.disagreement_rate(db)
    assert metric["cycles"] == 2 and metric["divergent"] == 1
    assert metric["rate"] == 0.5 and not metric["within_budget"]

    # clean cycles dilute it toward the <0.5% budget: 1 divergent in 201
    # cycles is 0.4975% — under budget only with real evidence behind it
    for _ in range(199):
        engine.reconcile_account(db, account)
        db.commit()
    metric = engine.disagreement_rate(db)
    assert metric["cycles"] == 201
    assert metric["rate"] < 0.005
    assert metric["within_budget"] is True


def test_run_cycle_covers_every_account(db, hot, relay, engine, account, user, paper_venue):
    from app.models.trading import Account

    second = Account(user_id=user.id, venue_id=paper_venue.id, label="recon-2",
                     environment="paper", api_enabled=True)
    db.add(second)
    db.commit()

    _seed_price(hot)
    assert _buy(relay, account).ok
    summary = engine.run_cycle(db)
    db.commit()
    assert summary == {"accounts": 2, "divergent_accounts": 0, "corrections": 0}
    assert db.query(ReconciliationEvent).count() == 2


def test_paper_book_survives_a_restart(db, hot, account):
    """The bug this replaced: the paper adapter kept its book in memory, so a
    restart made `venue_truth()` empty and the reconciler — which obeys the
    venue — closed every open position and recorded a divergence. The adapter
    is hydrated from the record now, so a fresh runtime sees the same book."""
    _seed_price(hot)
    first = Runtime()
    assert first.relay(db).submit(build_intent(
        account_id=account.id, instrument="EURUSD", side="buy", type="market",
        quantity=1.0, surface="ticket")).ok
    db.commit()

    # a deploy: a brand-new runtime, an empty adapter cache, the same record
    restarted = Runtime()
    result = ReconciliationEngine(restarted).reconcile_account(db, account)
    db.commit()

    assert result["positions_closed"] == 0
    assert result["positions_corrected"] == 0
    assert result["disagree"] is False
    position = db.query(Position).filter(Position.instrument == "EURUSD").one()
    assert position.status == "open" and position.qty == 1.0


# -- the API face (§24.2 on demand) -------------------------------------------

def test_reconciliation_api(db, client_factory, account, hot, relay, engine, empty_venue_book):
    client, auth = client_factory
    _seed_price(hot)
    position = Position(account_id=account.id, instrument="GBPUSD", qty=2.0,
                       avg_price=1.26, status="open", truth_label="computed")
    db.add(position)
    db.commit()

    resp = client.post(f"/api/accounts/{account.id}/reconcile", headers=auth)
    assert resp.status_code == 200
    assert resp.json()["positions_closed"] == 1

    events = client.get("/api/reconciliation", headers=auth).json()
    assert events[0]["disagree"] is True and events[0]["divergences"]

    metric = client.get("/api/reconciliation/metric", headers=auth).json()
    assert metric["cycles"] == 1 and metric["divergent"] == 1


@pytest.fixture()
def client_factory(db, user):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        resp = c.post("/api/auth/login", json={"email": user.email, "password": "password123"})
        token = resp.json()["token"]
        yield c, {"Authorization": f"Bearer {token}"}
