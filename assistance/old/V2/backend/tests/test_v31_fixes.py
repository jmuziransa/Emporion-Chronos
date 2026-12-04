"""v3.1 regression tests — async-call fixes, lab loop, pause flags,
notification producers, exposure cap, day-start equity, duplicate-order
position link, quant DELETE, billing usage metering + plan limits."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.database import Database, new_id, now
from app.engines.ai import mcp
from app.engines.automation import rules as auto_rules
from app.engines.backtest.service import BacktestEngine
from app.engines.billing.service import BillingEngine, UsageMeter
from app.engines.core.pausing import engine_paused
from app.engines.data.service import DataEngine
from app.engines.lab.service import LabEngine
from app.engines.monitoring.service import MonitoringEngine
from app.engines.notifications.service import NotificationEngine
from app.engines.risk import RiskContext, run_pipeline
from app.events import EventBus
from app.services import trading


# ------------------------------------------------------------------ fixtures
@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "fix.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


class FakeSettings:
    lab_interval_sec = 0.05


def _user(db) -> str:
    uid = new_id()
    db.execute(
        "INSERT INTO users(id,email,password_hash,role,is_active,created_at)"
        " VALUES(?,?,?,?,1,?)",
        (uid, f"{uid[:8]}@x.io", "h", "user", now()))
    return uid


def _paper_account(db, user_id: str, brokers=None) -> str:
    aid = new_id()
    if brokers is not None:
        brokers["paper"].create_account(aid, 10_000)
    db.execute(
        "INSERT INTO broker_accounts(id,user_id,platform,label,login_ref,"
        "credentials_enc,status,currency,initial_balance,balance,equity,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (aid, user_id, "paper", "paper acc", "acc-login", "{}", "connected",
         "USD", 10_000, 10_000, 10_000, now()))
    return aid


# ------------------------------------------------- async-call bugs (B1-B3)
def test_automation_notify_awaits_async_send(db, bus):
    """The notify action must AWAIT an async sender (used to drop it)."""
    calls = []

    class Notif:
        name = "notifications"

        async def send(self, user_id, subject, body, kinds=None):
            calls.append((user_id, subject))
            return [{"status": "sent"}]

    class Hub:
        notifications = Notif()

    ctx = {"db": db, "bus": bus, "hub": Hub(), "user_id": "u1"}
    out = asyncio.run(auto_rules.execute_actions(
        [{"type": "notify", "subject": "hi", "body": "there"}], ctx))
    assert out == ["notify"]
    assert calls == [("u1", "hi")]  # the send actually ran


def test_mcp_place_paper_order_places(db, bus):
    """MCP place_paper_order must place via the trading service (B2)."""
    from app.brokers.paper import PaperBroker

    brokers = {"paper": PaperBroker()}
    user_id = _user(db)
    account_id = _paper_account(db, user_id, brokers)

    class Hub:
        pass

    hub = Hub()
    hub.db, hub.bus, hub.brokers = db, bus, brokers

    out = asyncio.run(mcp.invoke_async(
        "place_paper_order",
        {"user_id": user_id, "account_id": account_id, "symbol": "BTCUSD",
         "side": "buy", "volume": 0.1}, hub))
    assert out["ok"] is True, out
    assert out["result"]["order"]["status"] == "filled"
    assert out["result"]["position"] is not None


def test_mcp_run_backtest_awaits(db, bus):
    """MCP run_backtest must execute the run, not queue it forever (B3)."""
    bt = BacktestEngine(db, bus, {}, None, hub=None)
    row = bt.create(user_id="u1", name="mcp bt", symbol="BTCUSD",
                    timeframe="1h", strategy_ref={})

    class Hub:
        backtest = bt

    out = asyncio.run(mcp.invoke_async(
        "run_backtest", {"user_id": "u1", "symbol": "BTCUSD"}, Hub()))
    assert out["ok"] is True, out
    run_id = out["result"]["run_id"]
    fresh = db.one("SELECT status FROM backtests WHERE id=?", (run_id,))
    assert fresh["status"] in ("done", "completed", "failed")  # actually ran


def test_mcp_invoke_sync_from_sync_context(db, bus):
    """Sync invoke() bridges to invoke_async outside a running loop."""
    data = DataEngine(db, bus, {}, None, hub=None)

    class Hub:
        pass

    hub = Hub()
    hub.db, hub.bus, hub.brokers = db, bus, {}
    hub.data = data

    out = mcp.invoke("read_market", {"symbol": "BTCUSD", "limit": 3}, hub)
    assert out["ok"] is True and len(out["result"]["candles"]) == 3


# ------------------------------------------------------- lab loop + pauses
def test_engine_paused_flag_helper(db):
    assert engine_paused(db, "lab") is False
    db.set_state("engine_lab_paused", "1")
    assert engine_paused(db, "lab") is True


def test_lab_start_runs_cycle_loop(db, bus):
    """start() spawns the supervisor: active strategies are evaluated (A1)."""
    engine = LabEngine(db, bus, {}, FakeSettings(), execution=None, hub=None)
    engine.create_strategy("u1", "rising", kind="builder", config={
        "rules": [{"if": {"left": "close", "op": ">", "right": 0},
                   "then": {"action": "buy"}}],
    }, symbol="BTCUSD", timeframe="1h")
    db.execute("UPDATE lab_strategies SET status='active', paper_account_id=? "
               "WHERE user_id='u1'", (new_id(),))

    async def scenario():
        await engine.start()
        assert engine._task is not None
        await asyncio.sleep(0.25)   # a few 0.05s cycles
        await engine.stop()

    asyncio.run(scenario())
    assert engine.cycles >= 1, "lab supervisor never cycled"
    # the strategy was evaluated (signals recorded; no execution engine
    # attached, so intent routing lands as no_execution/skipped)
    assert db.one("SELECT COUNT(*) AS n FROM lab_signals")["n"] >= 1


def test_lab_loop_honors_pause_flag(db, bus):
    """engine_lab_paused skips cycles while set (H2)."""
    engine = LabEngine(db, bus, {}, FakeSettings(), execution=None, hub=None)
    db.set_state("engine_lab_paused", "1")

    async def scenario():
        await engine.start()
        await asyncio.sleep(0.2)
        paused_cycles = engine.cycles
        db.set_state("engine_lab_paused", "0")
        await asyncio.sleep(0.2)
        await engine.stop()
        return paused_cycles

    paused_cycles = asyncio.run(scenario())
    assert paused_cycles == 0, "paused lab engine kept cycling"
    assert engine.cycles >= 1, "unpaused lab engine never resumed"


def test_pause_engine_action_sets_flag(db, bus):
    ctx = {"db": db, "bus": bus, "hub": None, "user_id": "u1"}
    out = asyncio.run(auto_rules.execute_actions(
        [{"type": "pause_engine", "engine": "copying"}], ctx))
    assert out == ["pause_engine:copying"]
    assert engine_paused(db, "copying") is True


# --------------------------------------------- notification producers (A2)
def test_trade_filled_notification(db, bus):
    """A manual fill writes a trade_filled outbox row."""
    from app.brokers.paper import PaperBroker

    brokers = {"paper": PaperBroker()}
    user_id = _user(db)
    account_id = _paper_account(db, user_id, brokers)

    class Hub:
        pass

    hub = Hub()
    hub.db, hub.bus, hub.brokers = db, bus, brokers
    hub.notifications = NotificationEngine(db, bus, {}, None, hub=hub)

    asyncio.run(trading.place_order(
        db, bus, brokers, user_id, account_id, symbol="BTCUSD", side="buy",
        volume=0.2, source="manual", hub=hub))
    row = db.one("SELECT * FROM notification_outbox ORDER BY created_at DESC")
    assert row and "BTCUSD" in row["subject"] and "Trade filled" in row["subject"]


def test_engine_down_notification(db, bus):
    """A failing engine notifies the admin via the engine_down template."""
    admin_id = new_id()
    db.execute(
        "INSERT INTO users(id,email,password_hash,role,is_active,created_at)"
        " VALUES(?,?,?,?,1,?)", (admin_id, "a@x.io", "h", "admin", now()))

    class BrokenEngine:
        name = "broken"

        def status(self):
            return {"state": "running", "last_error": "boom"}

    class Hub:
        def __init__(self):
            self.engines = {}

    hub = Hub()
    hub.engines["broken"] = BrokenEngine()
    hub.notifications = NotificationEngine(db, bus, {}, None, hub=hub)
    hub.engines["notifications"] = hub.notifications
    mon = MonitoringEngine(db, bus, {}, None, hub=hub)
    asyncio.run(mon.run_cycle())
    row = db.one("SELECT * FROM notification_outbox WHERE subject LIKE 'Engine down%'")
    assert row and "broken" in row["subject"]


def test_equity_guard_snapshot_failure_is_logged(db, bus):
    """A follower whose broker errors is logged, not silently skipped (B4)."""
    from app.engines.copying.service import CopyEngine

    engine = CopyEngine(db, bus, {}, None, hub=None)
    user_id = _user(db)
    copier_id = new_id()
    follower_id = new_id()
    db.execute(
        "INSERT INTO copiers(id,user_id,name,master_account_id,risk_type,"
        "risk_params,equity_guard,status,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (copier_id, user_id, "c", new_id(), "lot_multiplier", "{}",
         '{"enabled": 1, "max_daily_loss_pct": 5}', "active", now(), now()))
    # follower account exists but has NO adapter registered in brokers={}
    # -> _snapshot raises -> must be logged (not silently skipped)
    db.execute(
        "INSERT INTO broker_accounts(id,user_id,platform,label,status,currency,"
        "initial_balance,balance,equity,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (follower_id, user_id, "paper", "follower", "connected", "USD",
         10_000, 10_000, 10_000, now()))
    db.execute(
        "INSERT INTO copier_followers(id,copier_id,account_id,enabled,created_at)"
        " VALUES(?,?,?,?,?)", (new_id(), copier_id, follower_id, 1, now()))

    n = asyncio.run(engine._run_equity_guards())
    assert n == 0  # no breach fired
    row = db.one("SELECT * FROM copier_logs WHERE action='equity_guard'")
    assert row and "snapshot failed" in row["detail"]


# ------------------------------------- risk + equity fixes (M1, M2, M3)
def test_exposure_cap_blocks_over_limit():
    ctx = RiskContext(symbol="BTCUSD", side="buy", volume=2.0,
                      account_equity=10_000, account_balance=10_000,
                      day_start_equity=10_000, open_volume_lots=3.0,
                      max_open_volume=4.0)
    decision = run_pipeline(False, ctx)
    assert decision.approved is False
    assert decision.check == "caps"
    assert "max_open_volume" in decision.detail


def test_exposure_cap_allows_under_limit():
    ctx = RiskContext(symbol="BTCUSD", side="buy", volume=0.5,
                      account_equity=10_000, account_balance=10_000,
                      day_start_equity=10_000, open_volume_lots=3.0,
                      max_open_volume=4.0)
    assert run_pipeline(False, ctx).approved is True


def test_day_start_equity_carries_yesterday_close(db):
    """Before today's first snapshot, the daily-loss baseline is the last
    pre-midnight close — not current equity (M2)."""
    account_id = new_id()
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)
                 ).isoformat(timespec="seconds")
    db.execute(
        "INSERT INTO equity_snapshots(account_id,balance,equity,ts) VALUES(?,?,?,?)",
        (account_id, 10_000, 10_000, yesterday))
    db.execute(
        "INSERT INTO broker_accounts(id,user_id,platform,label,status,currency,"
        "initial_balance,balance,equity,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (account_id, "u9", "paper", "acc", "connected", "USD", 10_000, 9_000,
         9_000, now()))
    day_start = trading._day_start_equity(db, account_id)
    assert day_start == 10_000  # yesterday's close, not today's 9000


def test_duplicate_order_returns_linked_position(db, bus):
    """Replaying a client_order_id returns the original position (M3)."""
    from app.brokers.paper import PaperBroker

    brokers = {"paper": PaperBroker()}
    user_id = _user(db)
    account_id = _paper_account(db, user_id, brokers)
    coid = "dupe-test-1"
    first = asyncio.run(trading.place_order(
        db, bus, brokers, user_id, account_id, symbol="BTCUSD", side="buy",
        volume=0.1, client_order_id=coid))
    assert first["position"] is not None
    replay = asyncio.run(trading.place_order(
        db, bus, brokers, user_id, account_id, symbol="BTCUSD", side="buy",
        volume=0.1, client_order_id=coid))
    assert replay["duplicate"] is True
    assert replay["position"] is not None
    assert replay["position"]["id"] == first["position"]["id"]
    assert db.one("SELECT COUNT(*) AS n FROM positions")["n"] == 1


# --------------------------------- billing metering + limits (A3) + API
def test_usage_meter_allow_count_flush(db):
    billing = BillingEngine(db, EventBus(db), {}, None, hub=None)
    meter = UsageMeter(billing)
    assert meter.allow("u1", 3) is True
    assert meter.allow("u1", 3) is True
    assert meter.allow("u1", 3) is True
    assert meter.allow("u1", 3) is False   # 4th within the window
    assert meter.allow("u2", 3) is True    # other users unaffected
    meter.count("u1")
    meter.count("u1")
    meter.count("u1")
    meter.flush()
    assert billing.usage("u1")["api_calls"] == 3.0


def test_plan_limits_and_check_limit(db):
    billing = BillingEngine(db, EventBus(db), {}, None, hub=None)
    uid = _user(db)
    # free tier (no subscription): 3 accounts
    ok, _ = billing.check_limit(uid, "accounts")
    assert ok is True
    for i in range(3):
        db.execute(
            "INSERT INTO broker_accounts(id,user_id,platform,label,status,currency,"
            "initial_balance,balance,equity,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (new_id(), uid, "paper", f"acc{i}", "connected", "USD", 100, 100,
             100, now()))
    ok, reason = billing.check_limit(uid, "accounts")
    assert ok is False and "accounts 3/3" in reason


def test_api_plan_limit_402_on_fourth_account(client, auth):
    headers, _ = auth
    from tests.conftest import bind_paper

    for _ in range(3):
        bind_paper(client, headers)
    resp = client.post("/accounts", headers=headers, json={
        "platform": "paper", "label": "one too many",
        "credentials": {"starting_balance": 100}})
    assert resp.status_code == 402
    assert "plan limit" in resp.json()["detail"]


def test_quant_job_delete_endpoint(client, auth):
    headers, _ = auth
    from tests.conftest import bind_paper

    bind_paper(client, headers)
    resp = client.post("/api/v1/quant/jobs", headers=headers, json={
        "kind": "factors", "symbol": "BTCUSD", "timeframe": "1h"})
    assert resp.status_code in (200, 201), resp.text
    jid = resp.json()["job"]["id"]
    assert client.delete(f"/api/v1/quant/jobs/{jid}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/quant/jobs/{jid}", headers=headers).status_code == 404


def test_mcp_invoke_endpoint_places_order(client, auth):
    """The MCP API path uses the async dispatcher (awaited engine calls)."""
    headers, user = auth
    from tests.conftest import bind_paper

    account = bind_paper(client, headers)
    resp = client.post("/api/v1/ai/mcp/tools/place_paper_order/invoke",
                       headers=headers,
                       json={"args": {"user_id": user["id"],
                                      "account_id": account["id"],
                                      "symbol": "BTCUSD", "side": "buy",
                                      "volume": 0.1}})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True and body["result"]["order"]["status"] == "filled"
