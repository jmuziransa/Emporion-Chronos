"""Billing engine tests — everything zero by design (beta)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.database import Database
from app.engines.billing import PLAN_SPECS, BillingEngine
from app.events import EventBus

# ------------------------------------------------------------------ fixtures
@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "billing.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def engine(db, bus):
    eng = BillingEngine(db, bus, settings_obj=SimpleNamespace())
    eng.ensure_plans()
    return eng


# ------------------------------------------------------------------ plans
def test_ensure_plans_idempotent(engine, db):
    first = engine.ensure_plans()
    second = engine.ensure_plans()
    assert [p["code"] for p in first] == ["free", "pro", "enterprise"]
    assert [p["id"] for p in first] == [p["id"] for p in second]  # stable ids
    n = db.query("SELECT COUNT(*) n FROM billing_plans")[0]["n"]
    assert n == 3


def test_plan_specs_zero_prices_and_limits():
    by_code = {p["code"]: p for p in PLAN_SPECS}
    assert all(p["price_monthly"] == 0.0 for p in PLAN_SPECS)
    assert by_code["free"]["limits"] == {"max_accounts": 3, "max_copiers": 2,
                                         "max_strategies": 5, "api_rpm": 60}
    assert by_code["pro"]["limits"]["max_copiers"] == 20
    assert by_code["enterprise"]["limits"]["max_strategies"] == 500
    assert by_code["enterprise"]["limits"]["api_rpm"] == 6000


def test_list_plans_zero_prices(engine):
    plans = {p["code"]: p for p in engine.list_plans()}
    assert set(plans) == {"free", "pro", "enterprise"}
    assert all(p["price_monthly"] == 0.0 for p in plans.values())


# ------------------------------------------------------------ subscriptions
def test_subscribe_and_current(engine, db):
    cur = engine.current("u1")
    assert cur["plan"]["code"] == "free"      # default plan without a sub
    assert cur["subscription"] is None

    out = engine.subscribe("u1", "pro")
    assert out["plan"]["code"] == "pro"
    assert out["subscription"]["status"] == "active"

    cur = engine.current("u1")
    assert cur["plan"]["code"] == "pro"
    assert cur["plan"]["price_monthly"] == 0.0

    # resubscribing cancels the old active sub (never two active)
    engine.subscribe("u1", "enterprise")
    active = db.query("SELECT * FROM billing_subscriptions WHERE user_id='u1' "
                      "AND status='active'")
    assert len(active) == 1
    assert engine.current("u1")["plan"]["code"] == "enterprise"

    # unsubscribe falls back to free
    engine.unsubscribe("u1")
    assert engine.current("u1")["plan"]["code"] == "free"


def test_subscribe_unknown_plan_raises(engine):
    with pytest.raises(ValueError):
        engine.subscribe("u1", "diamond")


def test_subscribe_emits_event(engine, db):
    engine.subscribe("u1", "pro")
    evts = db.query("SELECT * FROM events WHERE type='billing.subscribed'")
    assert len(evts) == 1


# ------------------------------------------------------------------ invoices
def test_invoice_amount_zero_and_idempotent(engine):
    inv = engine.invoice("u1")
    assert inv["amount"] == 0.0
    assert inv["currency"] == "USD"
    assert inv["status"] == "paid"
    assert inv["lines"] == [{"item": "platform access (beta)", "amount": 0.0}]

    # same period -> same invoice row
    inv2 = engine.invoice("u1")
    assert inv2["id"] == inv["id"]
    assert engine.invoices("u1") == [inv2]

    # explicit period -> separate row, still zero
    inv3 = engine.invoice("u1", "2026-01-01T00:00:00+00:00",
                          "2026-02-01T00:00:00+00:00")
    assert inv3["amount"] == 0.0
    assert len(engine.invoices("u1")) == 2


# ------------------------------------------------------------------ usage
def test_usage_counter_increments(engine):
    engine.record_usage("u1", "api_calls")
    engine.record_usage("u1", "api_calls")
    engine.record_usage("u1", "api_calls", value=3)
    out = engine.record_usage("u1", "api_calls")   # +1 -> 1+1+3+1
    assert out["value"] == 6.0

    engine.record_usage("u1", "backtest_runs")
    usage = engine.usage("u1")
    assert usage == {"api_calls": 6.0, "backtest_runs": 1.0}

    # other users are isolated
    assert engine.usage("u2") == {}


# ------------------------------------------------------------------ summary
def test_summary_zero_due(engine):
    engine.subscribe("u1", "pro")
    engine.record_usage("u1", "copier_trades", value=7)
    engine.invoice("u1")
    s = engine.summary("u1")
    assert s["plan"]["code"] == "pro"
    assert s["usage"] == {"copier_trades": 7.0}
    assert len(s["invoices"]) == 1
    assert s["amount_due"] == 0.0  # beta: everything costs 0.00


# ------------------------------------------------------------------ engine
async def test_start_seeds_plans_and_status(db, bus):
    eng = BillingEngine(db, bus, settings_obj=SimpleNamespace())
    assert db.query("SELECT COUNT(*) n FROM billing_plans")[0]["n"] == 0
    await eng.start()
    await eng.start()  # idempotent
    assert db.query("SELECT COUNT(*) n FROM billing_plans")[0]["n"] == 3
    st = eng.status()
    assert st["name"] == "billing" and st["state"] == "running"
    assert st["plans"] == 3 and st["beta_zero"] is True
    assert await eng.run_cycle() == {"noop": True}
    await eng.stop()
    assert eng.status()["state"] == "idle"
