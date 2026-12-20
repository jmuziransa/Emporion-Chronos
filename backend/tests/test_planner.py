"""§8.3 — delay controls and the deferred-intent retry semantics; §8.1/§8.2
wired through the planner; §8.4 — the log records every skip reason."""

from datetime import datetime, timedelta, timezone

from app.engines.copying import (defer_intent, due_intents, mark_deferred,
                                  plan_leg, plan_group)
from app.models.copying import CopierLog, DeferredIntent

from conftest import LEADER_TRADE


def test_sample_delay_within_range():
    from app.engines.copying.deferral import sample_delay_ms

    assert sample_delay_ms({"type": "none", "min_ms": 0, "max_ms": 0}) == 0
    for _ in range(50):
        d = sample_delay_ms({"type": "range", "min_ms": 100, "max_ms": 500})
        assert 100 <= d <= 500


def test_defer_intent_sets_due_at_from_range(db, group):
    leg = group.legs[0]
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    row = defer_intent(db, leg.id, {"symbol": "EURUSD", "side": "buy"},
                       {"type": "range", "min_ms": 1000, "max_ms": 1000}, now=now)
    assert row.due_at == now + timedelta(seconds=1)
    assert row.state == "waiting"
    # not due yet
    assert due_intents(db, now=now) == []
    # due after the window
    due = due_intents(db, now=now + timedelta(milliseconds=1100))
    assert [d.id for d in due] == [row.id]


def test_retry_once_then_log(db, group):
    """§8.3: a deferred intent that fails execution is retried once, then
    logged (failed)."""
    leg = group.legs[0]
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    row = defer_intent(db, leg.id, {"symbol": "EURUSD"}, {"type": "range", "min_ms": 0, "max_ms": 0}, now=now)

    mark_deferred(db, row, applied=False, error="venue rejected: market closed")
    assert row.state == "waiting" and row.attempts == 1  # retried once

    mark_deferred(db, row, applied=False, error="venue rejected: market closed")
    assert row.state == "failed" and row.attempts == 2
    assert "market closed" in row.last_error

    mark_deferred(db, row, applied=True)  # an idempotent success overwrites nothing
    assert row.state == "applied"


# --- the planner's full path ------------------------------------------------

def test_planner_applies_clean_trade(db, group):
    result = plan_leg(db, group=group, leg=group.legs[0], trade=dict(LEADER_TRADE))
    assert result.state == "applied"
    assert result.mapped_symbol == "EURUSD"
    assert abs(result.lots - 0.8) < 1e-9  # multiplier default 1.0


def test_planner_logs_skip_reason_when_filter_blocks(db, group):
    leg = group.legs[0]
    leg.filters = {"symbols": {"allow": [], "deny": ["EURUSD"], "map": {}},
                   "magic": {"allow": [], "deny": []},
                   "comments": {"allow": [], "deny": []}, "direction": "same"}
    db.commit()
    result = plan_leg(db, group=group, leg=leg, trade=dict(LEADER_TRADE))
    assert result.state == "skipped"
    assert "denied" in result.reason
    # §8.4: the skip is visible immediately, with its reason
    log = db.query(CopierLog).filter(CopierLog.leg_id == leg.id).one()
    assert log.level == "skip" and "denied" in log.reason


def test_planner_applies_lot_refiner_and_ceiling(db, group):
    leg = group.legs[0]
    leg.sizing_profile = {"mode": "multiplier", "multiplier": 1.0, "fixed_lots": 0.1,
                          "risk_pct": 1.0,
                          "lot_refiner": {"min_lots": 0.0, "max_lots": 0.25}}
    leg.max_lot_ceiling = 0.20
    db.commit()
    result = plan_leg(db, group=group, leg=leg, trade=dict(LEADER_TRADE))
    assert result.lots == 0.20  # ceiling caps below the refiner's max


def test_planner_defers_with_delay_controls(db, group):
    leg = group.legs[0]
    leg.delay = {"type": "range", "min_ms": 500, "max_ms": 500}
    db.commit()
    result = plan_leg(db, group=group, leg=leg, trade=dict(LEADER_TRADE))
    assert result.state == "deferred"
    assert result.deferred_id is not None
    row = db.get(DeferredIntent, result.deferred_id)
    assert row.payload["symbol"] == "EURUSD"
    assert row.due_at > row.created_at


def test_planner_inverse_direction_flips_side(db, group):
    leg = group.legs[0]
    leg.filters = {"symbols": {"allow": [], "deny": [], "map": {}},
                   "magic": {"allow": [], "deny": []},
                   "comments": {"allow": [], "deny": []}, "direction": "inverse"}
    db.commit()
    plan_leg(db, group=group, leg=leg, trade=dict(LEADER_TRADE))
    row = db.query(DeferredIntent).filter(DeferredIntent.leg_id.isnot(None)).first()
    assert row is None                       # no delay configured: applied now
    # applied now (no delay) — check the copy event payload
    from app.models.copying import CopyEvent

    ev = db.query(CopyEvent).filter(CopyEvent.leg_id == leg.id).one()
    assert ev.payload["side"] == "sell"  # buy inverted (§49.13)


def test_planner_skips_paused_leg(db, group):
    leg = group.legs[0]
    leg.paused = True  # §3.2: pause copier without deleting
    db.commit()
    result = plan_leg(db, group=group, leg=leg, trade=dict(LEADER_TRADE))
    assert result.state == "skipped" and result.reason == "leg paused"


def test_plan_group_fans_out_to_all_active_legs(db, user, accounts, group):
    from app.models.copying import CopyLeg

    _, follower = accounts
    extra = CopyLeg(group_id=group.id, follower_account_id=follower.id, label="leg-2")
    db.add(extra)
    db.commit()
    db.refresh(group)
    results = plan_group(db, group=group, trade=dict(LEADER_TRADE))
    assert len(results) == 2
    assert all(r.state == "applied" for r in results)


def test_planner_skips_when_ceiling_drops_volume_below_venue_minimum(db, group):
    """§49.11's honest counsel, enforced after the ceiling: the refiner
    rounds up to min_lots, the ceiling can cap below it again, and the
    final word is the skip — an under-minimum order never goes out."""
    leg = group.legs[0]
    leg.sizing_profile = {"mode": "multiplier", "multiplier": 1.0, "fixed_lots": 0.1,
                          "risk_pct": 1.0,
                          "lot_refiner": {"min_lots": 0.10, "max_lots": 1.0}}
    leg.max_lot_ceiling = 0.05     # below the venue minimum
    db.commit()
    result = plan_leg(db, group=group, leg=leg, trade=dict(LEADER_TRADE))
    assert result.state == "skipped"
    assert result.reason == "computed volume below venue minimum"
    log = db.query(CopierLog).filter(CopierLog.leg_id == leg.id).order_by(
        CopierLog.id.desc()).first()
    assert log.payload["venue_minimum"] == 0.10
    assert log.payload["final_lots"] == 0.05
