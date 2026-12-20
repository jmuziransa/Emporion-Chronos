"""The Phase 0 gate (§42.5): a calendar event alert reaches a logged-in user
within 2 seconds; plus the delivery ledger (§57.3) and escalation (§26.2)."""

import asyncio
import time
from datetime import datetime, timedelta, timezone

from app.core.events import get_bus
from app.engines.alerts import fire_calendar_event, get_alert_engine
from app.models.news import AlertDelivery, AlertRule

import conftest  # noqa: F401 — env wiring


def _rule(user_id: int, classification: str = "critical") -> AlertRule:
    return AlertRule(
        user_id=user_id, name="high impact", kind="calendar",
        match={"impacts": ["high"], "event_types": [], "countries": []},
        classification=classification, channels=["inapp"],
    )


def test_rule_matches_high_impact(user):
    from app.engines.alerts import evaluate_rule

    rule = _rule(user.id)
    ok, _ = evaluate_rule(rule, {"event_type": "Non-Farm Payrolls", "impact": "high", "country": "USD"})
    assert ok
    ok, _ = evaluate_rule(rule, {"event_type": "Non-Farm Payrolls", "impact": "low", "country": "USD"})
    assert not ok


def test_rule_filters_by_type_and_country(user):
    from app.engines.alerts import evaluate_rule

    rule = _rule(user.id)
    rule.match = {"impacts": ["high"], "event_types": ["FOMC"], "countries": ["USD"]}
    ok, _ = evaluate_rule(rule, {"event_type": "FOMC Rate Decision", "impact": "high", "country": "USD"})
    assert ok
    ok, _ = evaluate_rule(rule, {"event_type": "ECB Rate", "impact": "high", "country": "EUR"})
    assert not ok


def test_calendar_alert_to_logged_in_user_within_2s(db, user):
    """The Phase 0 exit criterion, as a test: delivery p99 2 s on the event."""
    db.add(_rule(user.id))
    db.commit()

    received: list[dict] = []

    async def run():
        bus = get_bus()
        async with bus.subscribe(f"alerts:user:{user.id}") as nxt:
            event = {
                "event_type": "FOMC Rate Decision", "country": "USD", "impact": "high",
                "event_time": datetime.now(timezone.utc).isoformat(),
                "consensus": None, "symbols": ["EURUSD", "SPX500"],
            }
            t0 = time.perf_counter()
            deliveries = await fire_calendar_event(db, event)
            assert len(deliveries) == 1
            # drain the in-app delivery from the queue
            deadline = time.perf_counter() + 2.0
            while time.perf_counter() < deadline:
                payload = nxt()
                if payload is not None:
                    received.append(payload)
                    break
                await asyncio.sleep(0.001)
            return time.perf_counter() - t0

    elapsed = asyncio.run(run())
    assert received, "alert never reached the user's stream"
    assert "FOMC" in received[0]["message"]
    assert elapsed < 2.0, f"delivery took {elapsed:.3f}s — over the 2s budget (§42.5)"


def test_delivery_ledger_records_every_attempt(db, user):
    """§57.3: the ledger must be able to indict the platform."""
    db.add(_rule(user.id))
    db.commit()

    async def run():
        return await fire_calendar_event(db, {
            "event_type": "CPI y/y", "country": "USD", "impact": "high",
            "event_time": datetime.now(timezone.utc).isoformat(),
        })

    deliveries = asyncio.run(run())
    assert deliveries
    row = db.query(AlertDelivery).filter(AlertDelivery.user_id == user.id).one()
    assert row.state == "sent"
    assert row.attempts == 1
    assert row.classification == "critical"


def test_acknowledge_closes_the_escalation(db, user):
    rule = _rule(user.id)
    db.add(rule)
    db.commit()

    async def run():
        return await fire_calendar_event(db, {
            "event_type": "NFP", "country": "USD", "impact": "high",
            "event_time": datetime.now(timezone.utc).isoformat(),
        })

    deliveries = asyncio.run(run())
    engine = get_alert_engine()
    assert deliveries[0].delivery_id in engine._escalations
    assert engine.acknowledge(db, deliveries[0].delivery_id)
    assert deliveries[0].delivery_id not in engine._escalations
    row = db.get(AlertDelivery, deliveries[0].delivery_id)
    assert row.state == "acknowledged" and row.acknowledged_at is not None


def test_escalation_ladder_runs_from_the_ledger(db, user):
    """§26.2: critical unacknowledged 5 min escalates a channel; 15 min goes
    wide; 30-min repeats until acknowledged.

    The ladder reads the **ledger**, so the test moves the ledger row's clock
    (a restart would do the same thing to a fresh process): before 5 minutes
    nothing escalates, after it the row widens and its attempt count grows.
    """
    rule = _rule(user.id)
    db.add(rule)
    db.commit()

    async def fire():
        return await fire_calendar_event(db, {
            "event_type": "NFP", "country": "USD", "impact": "high",
            "event_time": datetime.now(timezone.utc).isoformat(),
        })

    delivery = asyncio.run(fire())[0]
    engine = get_alert_engine()
    row = db.get(AlertDelivery, delivery.delivery_id)

    # nothing is due inside the first five minutes
    assert engine.escalate_due(db) == []

    # five minutes later, with the row still unacknowledged
    later = datetime.now(timezone.utc) + timedelta(minutes=6)
    assert len(engine.escalate_due(db, now=later)) == 1
    db.refresh(row)
    assert row.state == "escalated"
    assert row.attempts == 2
    assert row.last_attempt_at is not None

    # a repeat needs the repeat window to pass on the ledger's own clock
    assert engine.escalate_due(db, now=later + timedelta(seconds=30)) == []
    assert len(engine.escalate_due(db, now=later + timedelta(minutes=31))) == 1
    db.refresh(row)
    assert row.attempts == 3

    # acknowledging stops the ladder for good
    assert engine.acknowledge(db, row.id)
    assert engine.escalate_due(db, now=later + timedelta(hours=2)) == []


def test_escalation_survives_a_restart(db, user):
    """A critical raised just before a deploy still escalates afterwards: the
    deadlines live in the ledger, not in the process's memory."""
    from app.engines.alerts import AlertEngine

    rule = _rule(user.id)
    db.add(rule)
    db.commit()

    async def fire():
        return await fire_calendar_event(db, {
            "event_type": "NFP", "country": "USD", "impact": "high",
            "event_time": datetime.now(timezone.utc).isoformat(),
        })

    delivery = asyncio.run(fire())[0]
    fresh_engine = AlertEngine()          # a new process, an empty in-memory index
    later = datetime.now(timezone.utc) + timedelta(minutes=6)
    escalated = fresh_engine.escalate_due(db, now=later)
    assert len(escalated) == 1
    assert escalated[0].delivery_id == delivery.delivery_id


def test_cooldown_suppresses_a_flapping_rule(db, user):
    """§35.8: a rule with a cooldown does not fire twice inside it."""
    rule = _rule(user.id)
    rule.cooldown_s = 600
    rule.classification = "warning"
    db.add(rule)
    db.commit()

    async def fire():
        return await fire_calendar_event(db, {
            "event_type": "NFP", "country": "USD", "impact": "high",
            "event_time": datetime.now(timezone.utc).isoformat(),
        })

    assert asyncio.run(fire())
    assert asyncio.run(fire()) == []      # inside the cooldown: suppressed
    assert db.query(AlertDelivery).count() == 1


def test_price_rule_fires_through_the_same_path(db, user, hot):
    """§35.8: a price rule is a rule, not a special case — it evaluates against
    the hot store's last quote and delivers through the same engine."""
    from app.data import make_tick
    from app.engines.alerts import scan_price_rules

    db.add(AlertRule(user_id=user.id, name="EURUSD above 1.09", kind="price",
                     match={"instrument": "EURUSD", "op": "above", "level": 1.09},
                     classification="warning", channels=["inapp"]))
    db.commit()
    hot.push_tick("EURUSD", make_tick("EURUSD", 1_700_000_000_000,
                                      bid=1.0900, ask=1.0902).to_dict())

    fired = scan_price_rules(db, hot)
    assert len(fired) == 1
    row = db.query(AlertDelivery).one()
    assert "EURUSD" in row.message and row.state == "sent"


def test_quiet_non_critical_never_escalates(db, user):
    rule = _rule(user.id, classification="warning")
    db.add(rule)
    db.commit()

    async def run():
        return await fire_calendar_event(db, {
            "event_type": "NFP", "country": "USD", "impact": "high",
            "event_time": datetime.now(timezone.utc).isoformat(),
        })

    deliveries = asyncio.run(run())
    assert deliveries
    assert get_alert_engine()._escalations == {}  # warnings never enter the ladder
