"""The copy engine v2 (Plan §46, §49) — leader-diff convergence, the
netting shadow, divergence halts, resync/rebase, and crash recovery from
table state. The follower account is the paper venue's per-account
simulated state (§54.2: paper-everywhere for tests)."""

import time

import pytest

from app.engines.copying import CopyEngine
from app.engines.relay.relay import build_intent
from app.models.copying import CopyEvent, CopyShadow, CopierLog
from app.models.trading import Order, Position
from app.runtime import get_runtime


@pytest.fixture()
def paper_venue(db):
    from app.models.trading import Venue

    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none", paper_default=True)
    db.add(v)
    db.commit()
    return v


@pytest.fixture()
def pair(db, user, paper_venue):
    """A leader and a follower on the paper venue, both copy-attested."""
    from app.models.trading import Account

    leader = Account(user_id=user.id, venue_id=paper_venue.id, label="leader",
                     environment="paper", balance=50_000, equity=50_000,
                     api_enabled=True, copying_allowed=True)
    follower = Account(user_id=user.id, venue_id=paper_venue.id, label="follower",
                       environment="paper", balance=20_000, equity=20_000,
                       api_enabled=True, copying_allowed=True)
    db.add_all([leader, follower])
    db.commit()
    return leader, follower


@pytest.fixture()
def copy_group(db, user, pair):
    from app.models.copying import CopyGroup, CopyLeg

    leader, follower = pair
    group = CopyGroup(owner_id=user.id, name="g", leader_account_id=leader.id)
    db.add(group)
    db.flush()
    leg = CopyLeg(group_id=group.id, follower_account_id=follower.id, label="leg-1")
    db.add(leg)
    db.commit()
    group.legs.append(leg)
    return group


@pytest.fixture()
def engine():
    return CopyEngine(get_runtime())


@pytest.fixture()
def client(db, user):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _seed_price(hot, instrument="EURUSD", price=1.0843):
    from app.data import make_tick

    hot.push_tick(instrument, make_tick(instrument, 1_700_000_000_000,
                                        bid=price - 0.00005, ask=price + 0.00005).to_dict())


def _leader_buy(db, hot, leader, qty=1.0, instrument="EURUSD"):
    _seed_price(hot, instrument)
    return get_runtime().relay(db).submit(build_intent(
        account_id=leader.id, instrument=instrument, side="buy",
        type="market", quantity=qty, surface="ticket"))


def _follower_position(db, follower):
    pos = db.query(Position).filter(Position.account_id == follower.id).all()
    return {p.instrument: p.qty for p in pos}


# -- the leader-diff --------------------------------------------------------

def test_leader_diff_converges_follower(db, hot, engine, copy_group, pair):
    """§49: the follower's position converges to f(leader position) — sized
    by the leg's profile, submitted as one diff, on the record."""
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "equity_proportional", "multiplier": 1.0,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()

    assert _leader_buy(db, hot, leader, qty=1.0).ok
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    # equity-proportional: 20k/50k of the leader's 1.0 lot = 0.4 lots
    assert summary["diffs_submitted"] == 1
    assert _follower_position(db, follower) == {"EURUSD": pytest.approx(0.4)}

    shadow = db.query(CopyShadow).one()
    assert shadow.target_qty == pytest.approx(0.4)
    assert shadow.shadow_qty == pytest.approx(0.4)

    event = db.query(CopyEvent).filter(CopyEvent.kind == "diff_applied").one()
    assert event.payload["diff"] == pytest.approx(0.4)
    logs = db.query(CopierLog).filter(CopierLog.event == "applied").all()
    assert logs and logs[0].payload["instrument"] == "EURUSD"


def test_incremental_diff_only_submits_the_change(db, hot, engine, copy_group, pair):
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 0.4,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()

    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.4)

    # the leader adds 0.5 — the follower's diff is only the increment
    _leader_buy(db, hot, leader, qty=0.5)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    assert summary["diffs_submitted"] == 1
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.4 + 0.2)
    copy_orders = [o for o in db.query(Order).filter(Order.surface == "copy").all()]
    assert len(copy_orders) == 2
    assert copy_orders[-1].quantity == pytest.approx(0.2)


def test_leader_flat_closes_the_follower(db, hot, engine, copy_group, pair):
    """The diff model has no orphaned exposure: the leader's flat is the
    follower's target zero (a managed instrument stays managed)."""
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 1.0,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()

    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(1.0)

    # the leader closes: the next diff closes the follower
    adapter = get_runtime().adapter_for(db, leader)
    adapter.close_position("EURUSD")
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    assert _follower_position(db, follower).get("EURUSD", 0.0) == pytest.approx(0.0)
    assert summary["halts"] == 0 and summary["deferred_failed"] == 0
    shadow = db.query(CopyShadow).one()
    assert shadow.target_qty == 0.0 and shadow.shadow_qty == pytest.approx(0.0)


# -- the netting shadow and divergence (§46.5, §49.6) ------------------------

def test_external_trade_on_follower_halts_the_leg(db, hot, engine, copy_group, pair):
    """The engine's book vs the venue's word: drift the engine did not
    submit halts the leg — the engine never guesses whether the drift was
    deliberate."""
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 0.4,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()
    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    # a manual trade lands on the follower (outside the engine)
    _seed_price(hot, "EURUSD", 1.0850)
    get_runtime().relay(db).submit(build_intent(
        account_id=follower.id, instrument="EURUSD", side="buy",
        type="market", quantity=0.2, surface="ticket"))
    db.commit()
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.6)

    summary = engine.cycle_group(db, copy_group)
    db.commit()

    leg = copy_group.legs[0]
    assert leg.state == "halted" and "deviates from the engine's book" in leg.halted_reason
    assert summary["halts"] == 1 and summary["diffs_submitted"] == 0
    # no corrective order was submitted — the halt asks, it does not act
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.6)
    kinds = [e.kind for e in db.query(CopyEvent).all()]
    assert "halt" in kinds


def test_rail_rejection_halts_on_divergence_threshold(db, hot, engine, copy_group, pair):
    """§49.6: when the follower cannot reach the target (here: the
    allowlist rail rejects the copy entry), the divergence threshold
    decides between keep trying and stop trying."""
    leader, follower = pair
    copy_group.legs[0].halt_on_divergence_pct = 50.0
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 0.4,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()
    # the follower's own rails forbid EURUSD entries
    follower.rails = {"allowlist": ["XAUUSD"], "max_open_positions": 5,
                      "daily_loss_limit": 0.05, "max_orders_per_day": 200}
    db.commit()

    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    assert summary["diffs_submitted"] == 0
    leg = copy_group.legs[0]
    assert leg.state == "halted" and "diverged" in leg.halted_reason
    events = {e.kind for e in db.query(CopyEvent).all()}
    assert "rail_reject" in events and "halt" in events
    logs = db.query(CopierLog).filter(CopierLog.event == "rejected").all()
    assert logs and "EURUSD is not enabled" in logs[0].reason


# -- resync / rebase (§49.6) ---------------------------------------------------

def test_resync_asks_then_batches(db, hot, engine, copy_group, pair):
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 0.4,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()
    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    # external drift halts the leg
    _seed_price(hot, "EURUSD", 1.0850)
    get_runtime().relay(db).submit(build_intent(
        account_id=follower.id, instrument="EURUSD", side="buy",
        type="market", quantity=0.2, surface="ticket"))
    summary = engine.cycle_group(db, copy_group)
    db.commit()
    assert copy_group.legs[0].state == "halted"

    # ask (the default): no orders without confirmation
    asked = engine.resync(db, copy_group.legs[0], confirm=False)
    assert asked["resync"] == "ask"

    # batch: the follower is forced back to the leader's shape
    summary = engine.resync(db, copy_group.legs[0], confirm=True)
    assert summary["diffs_submitted"] == 1
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.4)
    leg = copy_group.legs[0]
    assert leg.state == "active"
    shadow = db.query(CopyShadow).one()
    assert shadow.rebase_offset == 0.0 and shadow.shadow_qty == pytest.approx(0.4)
    kinds = [e.kind for e in db.query(CopyEvent).all()]
    assert "resync" in kinds


def test_rebase_preserves_deviation_as_baseline(db, hot, engine, copy_group, pair):
    """§46.4 delta behavior: after a rebase, the follower keeps its
    intentional deviation, and copying continues from the new baseline —
    the next leader change moves the follower by the delta only."""
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 0.4,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()
    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    # external drift + halt, then the owner accepts the deviation
    _seed_price(hot, "EURUSD", 1.0850)
    get_runtime().relay(db).submit(build_intent(
        account_id=follower.id, instrument="EURUSD", side="buy",
        type="market", quantity=0.2, surface="ticket"))
    summary = engine.cycle_group(db, copy_group)
    db.commit()
    assert copy_group.legs[0].state == "halted"

    result = engine.rebase(db, copy_group.legs[0])
    assert result["rebased"] == 1
    leg = copy_group.legs[0]
    assert leg.state == "active"
    shadow = db.query(CopyShadow).one()
    assert shadow.rebase_offset == pytest.approx(0.2)
    assert shadow.target_qty == pytest.approx(0.6)

    # a cycle at the new baseline submits nothing
    summary = engine.cycle_group(db, copy_group)
    assert summary["diffs_submitted"] == 0
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.6)

    # the leader's next change moves the follower by the delta only
    _leader_buy(db, hot, leader, qty=0.5)
    summary = engine.cycle_group(db, copy_group)
    db.commit()
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.6 + 0.2)
    kinds = [e.kind for e in db.query(CopyEvent).all()]
    assert "rebase" in kinds


# -- delay + crash recovery (§8.3, §49.12) --------------------------------------

def test_delayed_diff_submits_when_due(db, hot, engine, copy_group, pair):
    leader, follower = pair
    leg = copy_group.legs[0]
    leg.sizing_profile = {"mode": "multiplier", "multiplier": 1.0,
                          "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    leg.delay = {"type": "range", "min_ms": 200, "max_ms": 300}
    db.commit()

    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    # deferred, not submitted — the follower has nothing yet
    assert summary["diffs_submitted"] == 0
    assert "EURUSD" not in _follower_position(db, follower)
    from app.models.copying import DeferredIntent

    deferred = db.query(DeferredIntent).one()
    assert deferred.state == "waiting"

    time.sleep(0.4)      # the delay window passes
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    assert summary["deferred_applied"] == 1
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(1.0)
    assert db.query(DeferredIntent).one().state == "applied"


def test_crash_recovery_resumes_from_tables(db, hot, engine, copy_group, pair):
    """§49.12's invariants: the engine holds no precious state — a fresh
    engine instance over the same tables continues the convergence exactly
    where the old one left it."""
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 0.4,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()
    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    # the "crash": a brand-new engine over the same runtime
    from app.engines.copying import CopyEngine as FreshEngine

    fresh = FreshEngine(get_runtime())
    _leader_buy(db, hot, leader, qty=0.5)
    summary = fresh.cycle_group(db, copy_group)
    db.commit()

    # it submitted only the new increment — the shadows carried over
    assert summary["diffs_submitted"] == 1
    assert _follower_position(db, follower)["EURUSD"] == pytest.approx(0.6)


def test_copying_attestation_gates_the_engine(db, hot, engine, copy_group, pair):
    leader, follower = pair
    follower.copying_allowed = False       # §44.2: the revocation mid-flight
    db.commit()
    _leader_buy(db, hot, leader, qty=1.0)
    summary = engine.cycle_group(db, copy_group)
    db.commit()

    assert summary["diffs_submitted"] == 0
    assert "EURUSD" not in _follower_position(db, follower)
    logs = db.query(CopierLog).filter(CopierLog.reason == "copying not attested on the follower account").all()
    assert logs


# -- the API surface --------------------------------------------------------------

def test_copy_api_cycle_state_resync(client, auth, db, hot, copy_group, pair):
    leader, follower = pair
    copy_group.legs[0].sizing_profile = {
        "mode": "multiplier", "multiplier": 1.0,
        "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0}}
    db.commit()
    _leader_buy(db, hot, leader, qty=1.0)

    resp = client.post(f"/api/copiers/groups/{copy_group.id}/cycle", headers=auth)
    assert resp.status_code == 200 and resp.json()["diffs_submitted"] == 1

    state = client.get(f"/api/copiers/groups/{copy_group.id}/state", headers=auth).json()
    leg = state["legs"][0]
    assert leg["state"] == "active"
    assert leg["instruments"][0]["instrument"] == "EURUSD"
    assert leg["instruments"][0]["target"] == pytest.approx(1.0)
    assert leg["instruments"][0]["actual"] == pytest.approx(1.0)
    assert leg["instruments"][0]["divergent"] is False

    # resync without confirm asks; with confirm it converges
    resp = client.post(f"/api/copiers/groups/{copy_group.id}/legs/{copy_group.legs[0].id}/resync",
                       headers=auth, json={"confirm": False})
    assert resp.json()["resync"] == "ask"
    resp = client.post(f"/api/copiers/groups/{copy_group.id}/legs/{copy_group.legs[0].id}/rebase",
                       headers=auth)
    assert resp.status_code == 200 and resp.json()["rebased"] == 1
