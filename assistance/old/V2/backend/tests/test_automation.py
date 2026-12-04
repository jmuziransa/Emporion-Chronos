"""Automation engine tests — trigger DSL, actions, cooldown, metrics."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.database import Database, new_id, now
from app.events import EventBus
from app.engines.automation import rules
from app.engines.automation.service import AutomationEngine


class StubHub:
    """Hub stub without data/notifications engines (fallback paths)."""

    def __init__(self, db, bus):
        self.db = db
        self.bus = bus
        self.brokers = {}
        self.engines = {}

    @property
    def data(self):
        return self.engines.get("data")

    @property
    def notifications(self):
        return None

    def status(self):
        return {k: e.status() for k, e in self.engines.items()}


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "auto.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def hub(db, bus):
    return StubHub(db, bus)


@pytest.fixture()
def engine(db, bus, hub):
    eng = AutomationEngine(db, bus, {}, None, hub=hub)
    hub.engines["automation"] = eng
    return eng


@pytest.fixture()
def user():
    return new_id()


def _bind_account(db, user, initial=10_000.0, equity=10_000.0):
    db.execute(
        "INSERT INTO broker_accounts(id,user_id,platform,label,status,"
        "initial_balance,balance,equity,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (new_id(), user, "paper", "T", "connected", initial, equity, equity,
         now()))


METRICS = {"daily_drawdown_pct": 5.0, "daily_pnl": -120.0, "open_positions": 3,
           "equity": 9_000.0, "engine_down": False, "time_utc_hhmm": "13:30",
           "news_window": False}


# ---------------------------------------------------------------- triggers
def test_evaluate_trigger_operators():
    assert rules.evaluate_trigger(
        {"metric": "daily_drawdown_pct", "op": ">", "value": 3}, METRICS)
    assert not rules.evaluate_trigger(
        {"metric": "daily_drawdown_pct", "op": ">", "value": 5}, METRICS)
    assert rules.evaluate_trigger(
        {"metric": "daily_drawdown_pct", "op": ">=", "value": 5}, METRICS)
    assert rules.evaluate_trigger(
        {"metric": "daily_pnl", "op": "<", "value": 0}, METRICS)
    assert rules.evaluate_trigger(
        {"metric": "open_positions", "op": "<=", "value": 3}, METRICS)
    assert rules.evaluate_trigger(
        {"metric": "equity", "op": "==", "value": 9000}, METRICS)
    assert rules.evaluate_trigger(
        {"metric": "equity", "op": "!=", "value": 9001}, METRICS)


def test_evaluate_trigger_bool_string_and_edge_cases():
    assert rules.evaluate_trigger(
        {"metric": "engine_down", "op": "==", "value": True}, METRICS) is False
    assert rules.evaluate_trigger(
        {"metric": "engine_down", "op": "==", "value": False}, METRICS) is True
    assert rules.evaluate_trigger(
        {"metric": "time_utc_hhmm", "op": "==", "value": "13:30"}, METRICS)
    assert rules.evaluate_trigger(
        {"metric": "time_utc_hhmm", "op": ">", "value": "13:00"}, METRICS)
    # unknown metric / bad op / malformed trigger
    assert rules.evaluate_trigger({"metric": "nope", "op": ">", "value": 1},
                                  METRICS) is False
    assert rules.evaluate_trigger({"metric": "equity", "op": "!!", "value": 1},
                                  METRICS) is False
    assert rules.evaluate_trigger(None, METRICS) is False
    assert rules.evaluate_trigger({"metric": "equity"}, METRICS) is False


def test_time_rule_matches_current_time(engine):
    hhmm = datetime.now(timezone.utc).strftime("%H:%M")
    metrics = engine.metrics_for(new_id())
    assert metrics["time_utc_hhmm"] == hhmm
    assert rules.evaluate_trigger(
        {"metric": "time_utc_hhmm", "op": "==", "value": hhmm}, metrics)


# ---------------------------------------------------------------- metrics
def test_metrics_for_user(engine, db, user):
    _bind_account(db, user, initial=10_000.0, equity=8_500.0)
    metrics = engine.metrics_for(user)
    assert metrics["equity"] == 8_500.0
    assert metrics["daily_drawdown_pct"] == 15.0   # (10000-8500)/10000
    assert metrics["daily_pnl"] == 0.0
    assert metrics["open_positions"] == 0
    assert metrics["engine_down"] is False
    assert metrics["news_window"] is False
    assert "time_utc_hhmm" in metrics


def test_metrics_daily_pnl_from_today_deals(engine, db, user):
    _bind_account(db, user)
    acc = db.one("SELECT id FROM broker_accounts WHERE user_id=?", (user,))
    today = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.execute(
        "INSERT INTO deals(id,account_id,user_id,position_id,symbol,side,volume,"
        "price,profit,commission,swap,kind,ts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (new_id(), acc["id"], user, None, "EURUSD", "sell", 0.1, 1.08, 50.0,
         2.0, 0.0, "exit", today))
    metrics = engine.metrics_for(user)
    assert metrics["daily_pnl"] == 48.0


# ---------------------------------------------------------------- actions
async def test_drawdown_rule_fires_close_all_and_notify(engine, db, user):
    _bind_account(db, user, initial=10_000.0, equity=8_500.0)
    engine.create_rule(user, "dd guard",
                       {"metric": "daily_drawdown_pct", "op": ">", "value": 10},
                       [{"type": "close_all"},
                        {"type": "notify", "subject": "Drawdown!",
                         "body": "daily limit breached"}],
                       cooldown_sec=300)
    result = await engine.run_cycle()
    assert result["fired"] == 1
    run = engine.runs(user)[0]
    assert run["triggered"] is True
    assert any(a.startswith("close_all") for a in run["actions_taken"])
    assert "notify" in run["actions_taken"]
    # notify fell back to the outbox (no notifications engine on the stub hub)
    outbox = db.query("SELECT * FROM notification_outbox")
    assert len(outbox) == 1
    assert outbox[0]["subject"] == "Drawdown!"
    assert outbox[0]["status"] == "not_configured"
    # event emitted
    evt = db.one("SELECT * FROM events WHERE type='automation.fired'")
    assert evt is not None


async def test_cooldown_prevents_refire(engine, db, user):
    _bind_account(db, user, initial=10_000.0, equity=8_000.0)
    engine.create_rule(user, "cooldown check",
                       {"metric": "daily_drawdown_pct", "op": ">", "value": 5},
                       [{"type": "notify", "subject": "x", "body": "y"}],
                       cooldown_sec=3600)
    first = await engine.run_cycle()
    assert first["fired"] == 1
    second = await engine.run_cycle()
    assert second["fired"] == 0
    runs = engine.runs(user)
    assert len([r for r in runs if r["triggered"]]) == 1
    assert runs[0]["triggered"] is False
    assert "cooldown" in runs[0]["detail"]


async def test_rule_does_not_fire_when_condition_false(engine, db, user):
    _bind_account(db, user)      # no drawdown
    engine.create_rule(user, "never fires",
                       {"metric": "daily_drawdown_pct", "op": ">", "value": 50},
                       [{"type": "close_all"}])
    result = await engine.run_cycle()
    assert result["fired"] == 0
    assert engine.runs(user) == []


async def test_pause_engine_sets_state_flag(engine, db, user):
    _bind_account(db, user, initial=10_000.0, equity=9_000.0)
    engine.create_rule(user, "circuit breaker",
                       {"metric": "daily_drawdown_pct", "op": ">", "value": 5},
                       [{"type": "pause_engine", "engine": "strategies"}])
    await engine.run_cycle()
    assert db.get_state("engine_strategies_paused") == "1"
    assert db.get_state("engine_copying_paused") is None   # only the target


async def test_kill_switch_and_pause_copier_actions(engine, db, user):
    _bind_account(db, user)
    db.execute(
        "INSERT INTO copiers(id,user_id,name,master_account_id,status,"
        "risk_type,risk_params,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (new_id(), user, "C1", "master-1", "active", "fixed_lot", "{}", now(),
         now()))
    ctx = {"db": db, "bus": bus, "hub": engine.hub, "brokers": {},
           "user_id": user}
    taken = await rules.execute_actions(
        [{"type": "set_kill_switch", "value": True},
         {"type": "pause_copier"},
         {"type": "pause_strategies"}], ctx)
    assert any(a.startswith("set_kill_switch:true") for a in taken)
    assert any(a.startswith("pause_copier:1") for a in taken)
    assert any(a.startswith("pause_strategies") for a in taken)
    assert db.get_state("kill_switch") == "1"
    assert db.one("SELECT status FROM copiers")["status"] == "paused"
    # unknown action types never raise
    assert await rules.execute_actions([{"type": "warp_drive"}], ctx) == []


# ---------------------------------------------------------------- CRUD
def test_rules_crud(engine, db, user):
    rule = engine.create_rule(user, "equity floor",
                              {"metric": "equity", "op": "<", "value": 5000},
                              [{"type": "close_all"}], cooldown_sec=60)
    assert rule["enabled"] is True and rule["cooldown_sec"] == 60
    assert rule["trigger"]["metric"] == "equity"
    assert engine.get_rule(rule["id"])["name"] == "equity floor"
    upd = engine.update_rule(rule["id"], name="floor v2", enabled=False,
                             cooldown_sec=120,
                             trigger={"metric": "equity", "op": "<", "value": 4000})
    assert upd["name"] == "floor v2" and upd["enabled"] is False
    assert upd["cooldown_sec"] == 120 and upd["trigger"]["value"] == 4000
    assert engine.list_rules(user)[0]["id"] == rule["id"]
    assert engine.update_rule("missing") is None
    assert engine.delete_rule(rule["id"])["ok"] is True
    assert engine.get_rule(rule["id"]) is None


def test_create_rule_validation(engine, user):
    with pytest.raises(ValueError):
        engine.create_rule(user, "bad", {}, [{"type": "close_all"}])
    with pytest.raises(ValueError):
        engine.create_rule(user, "bad",
                           {"metric": "equity", "op": "<", "value": 1}, [])


async def test_disabled_rules_are_not_evaluated(engine, db, user):
    _bind_account(db, user, initial=10_000.0, equity=1_000.0)
    rule = engine.create_rule(user, "off",
                              {"metric": "daily_drawdown_pct", "op": ">",
                               "value": 5}, [{"type": "close_all"}])
    engine.update_rule(rule["id"], enabled=False)
    result = await engine.run_cycle()
    assert result["rules"] == 0 and result["fired"] == 0


async def test_engine_status_and_start_stop(engine):
    st = engine.status()
    assert st["engine"] == "automation" and st["state"] in ("running", "idle")
    await engine.start()
    assert engine.status()["state"] == "running"
    await engine.stop()          # idempotent
    await engine.stop()
    out = await engine.run_cycle()
    assert out["ok"] is True and out["rules"] == 0
