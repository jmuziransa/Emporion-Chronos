"""Chronos Bridge tests — protocol, server, client+simulator end-to-end.

The terminal simulators run the SAME ChronosBridgeBackend code path as the
HTTP router, so these tests prove the full bridge loop (hello -> place ->
poll+execute+ack -> partial close -> close -> positions synced) without a
real MetaTrader terminal.  The partial-close proof is
`test_end_to_end_place_partial_close_close`.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.bridges.common.protocol import (
    check_token,
    new_request_id,
    validate_command,
)
from app.bridges.mt4.client import ChronosMT4Client
from app.bridges.mt5.client import ChronosMT5Client
from app.bridges.mt5.simulator import TerminalSimulator
from app.bridges.server import ChronosBridgeBackend, create_bridge_server
from app.brokers.base import AdapterContext
from app.database import Database, now
from app.events import EventBus

# ------------------------------------------------------------------ fixtures
@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "bridge.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def settings():
    return SimpleNamespace(bridge_ack_timeout_sec=2.0, bridge_poll_ms=250,
                           bridge_token="")


@pytest.fixture()
def client5(db, bus, settings):
    """HTTP client against the real router (fresh FastAPI app)."""
    app = FastAPI()
    app.include_router(create_bridge_server("mt5", db, bus, settings))
    with TestClient(app) as c:
        yield c


def ctx_for(account_ref: str) -> AdapterContext:
    return AdapterContext(account_id="acc-1",
                          credentials={"account_ref": account_ref})


async def drive(task: asyncio.Task, sim: TerminalSimulator, timeout: float = 8.0):
    """Run the simulator pump while the client task waits for its ack."""
    deadline = time.monotonic() + timeout
    while not task.done():
        await asyncio.sleep(0)
        await sim.pump()
        if time.monotonic() > deadline:
            break
    return await task


# ------------------------------------------------------------------ protocol
def test_validate_command_rejects_bad():
    ok, errors = validate_command({"action": "NUKE"})
    assert not ok and any("unknown action" in e for e in errors)

    ok, errors = validate_command({"action": "OPEN"})  # no symbol/side/volume
    assert not ok
    joined = " | ".join(errors)
    assert "symbol" in joined and "side" in joined and "volume" in joined

    ok, errors = validate_command({"action": "OPEN", "symbol": "EURUSD",
                                   "side": "buy", "order_type": "limit",
                                   "volume": 0.1})  # limit without price
    assert not ok and any("price" in e for e in errors)

    ok, errors = validate_command({"action": "CLOSE_PARTIAL", "ticket": "1",
                                   "close_volume": 0})
    assert not ok and any("close_volume" in e for e in errors)


def test_validate_command_accepts_good():
    ok, errors = validate_command({"action": "OPEN", "symbol": "EURUSD",
                                   "side": "buy", "order_type": "market",
                                   "volume": 0.1, "sl": 1.09, "tp": 1.12})
    assert ok, errors
    ok, errors = validate_command({"action": "CLOSE_PARTIAL", "ticket": "5",
                                   "close_volume": 0.05})
    assert ok, errors
    ok, _ = validate_command({"action": "PING"})
    assert ok


def test_new_request_id_unique():
    ids = {new_request_id() for _ in range(100)}
    assert len(ids) == 100


def test_check_token_dev_mode(monkeypatch):
    monkeypatch.setattr("app.config.settings.bridge_token", "")
    ok, dev = check_token("anything")
    assert ok and dev


def test_check_token_strict(monkeypatch):
    monkeypatch.setattr("app.config.settings.bridge_token", "sekrit")
    ok, dev = check_token("wrong")
    assert not ok and not dev
    ok, dev = check_token("sekrit")
    assert ok and not dev
    ok, _ = check_token(None)
    assert not ok


# ------------------------------------------------------------------ server
def test_hello_creates_terminal(client5, db):
    resp = client5.post("/bridges/mt5/v1/hello", json={
        "platform": "mt5", "account_login": "10001", "broker": "Exness",
        "currency": "USD", "leverage": 200, "symbols": ["EURUSD"],
        "timezone_utc_offset": 0, "terminal_build": 4260,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["poll_interval_ms"] == 250
    assert "server_time" in body
    row = db.one("SELECT * FROM bridge_terminals WHERE platform='mt5' AND account_ref='10001'")
    assert row is not None and row["broker"] == "Exness"
    # upsert (hello twice -> one row)
    client5.post("/bridges/mt5/v1/hello", json={
        "platform": "mt5", "account_login": "10001", "broker": "Exness 2",
        "symbols": []})
    rows = db.query("SELECT * FROM bridge_terminals WHERE account_ref='10001'")
    assert len(rows) == 1 and rows[0]["broker"] == "Exness 2"


def test_hello_rejects_bad_token(client5, monkeypatch):
    monkeypatch.setattr("app.config.settings.bridge_token", "sekrit")
    resp = client5.post("/bridges/mt5/v1/hello",
                        json={"platform": "mt5", "account_login": "1"},
                        headers={"X-Chronos-Token": "nope"})
    assert resp.status_code == 401
    assert resp.json()["ok"] is False
    # correct token passes
    resp = client5.post("/bridges/mt5/v1/hello",
                        json={"platform": "mt5", "account_login": "1"},
                        headers={"X-Chronos-Token": "sekrit"})
    assert resp.status_code == 200 and resp.json()["ok"] is True


def test_poll_returns_pending_and_marks_sent(db, bus):
    backend = ChronosBridgeBackend(db, bus)
    enq = backend.enqueue("mt5", "10001", {
        "action": "OPEN", "symbol": "EURUSD", "side": "buy",
        "order_type": "market", "volume": 0.1})
    assert enq["ok"]
    out = backend.poll("mt5", "10001")
    assert out["ok"] and len(out["commands"]) == 1
    cmd = out["commands"][0]
    assert cmd["action"] == "OPEN" and cmd["request_id"] == enq["request_id"]
    row = db.one("SELECT status FROM bridge_commands WHERE request_id=?",
                 (enq["request_id"],))
    assert row["status"] == "sent"
    # second poll: nothing pending anymore
    out2 = backend.poll("mt5", "10001")
    assert out2["commands"] == []


def test_poll_expires_stale_commands(db, bus):
    backend = ChronosBridgeBackend(db, bus)
    enq = backend.enqueue("mt5", "10001", {
        "action": "OPEN", "symbol": "EURUSD", "side": "buy",
        "order_type": "market", "volume": 0.1,
        "expires_at": "2000-01-01T00:00:00+00:00"})
    assert enq["ok"]
    out = backend.poll("mt5", "10001")
    assert out["commands"] == []  # expired before delivery
    row = db.one("SELECT status FROM bridge_commands WHERE request_id=?",
                 (enq["request_id"],))
    assert row["status"] == "expired"


def test_ack_updates_command_and_emits(db, bus):
    backend = ChronosBridgeBackend(db, bus)
    enq = backend.enqueue("mt5", "10001", {"action": "PING"})
    backend.poll("mt5", "10001")
    res = backend.ack("mt5", {"request_id": enq["request_id"], "ok": True,
                              "ticket": "500001", "retcode": 10009,
                              "detail": "pong"})
    assert res["ok"] and res["status"] == "acked"
    row = db.one("SELECT status, result FROM bridge_commands WHERE request_id=?",
                 (enq["request_id"],))
    assert row["status"] == "acked"
    assert '"ticket": "500001"' in row["result"] or '"ticket":"500001"' in row["result"]
    evts = db.query("SELECT * FROM events WHERE type='bridge.event'")
    assert any('"kind": "ack"' in e["payload"] for e in evts)
    # unknown request_id is rejected, not raised
    bad = backend.ack("mt5", {"request_id": "missing", "ok": True})
    assert bad["ok"] is False


def test_events_stored_and_mirror_updated(db, bus):
    db.execute(
        "INSERT INTO broker_accounts(id, user_id, platform, label, login_ref, "
        "status, currency, balance, equity, created_at) "
        "VALUES('ba1','u1','chrono_mt5','MT5 live','10001','connected','USD',0,0,?)",
        (now(),))
    backend = ChronosBridgeBackend(db, bus)
    res = backend.post_events("mt5", {"account_ref": "10001", "events": [
        {"type": "account", "data": {"login": "10001", "currency": "EUR",
                                     "balance": 5500.0, "equity": 5600.0}},
        {"type": "positions", "data": {"positions": [
            {"ticket": "500001", "symbol": "EURUSD", "side": "buy",
             "volume": 0.5, "open_price": 1.10, "current_price": 1.105,
             "profit": 25.0}]}},
    ]})
    assert res["ok"] and res["stored"] == 2
    # bridge_events rows
    rows = db.query("SELECT * FROM bridge_events WHERE account_ref='10001'")
    assert len(rows) == 2
    # broker mirror updated
    acc = db.one("SELECT * FROM broker_accounts WHERE id='ba1'")
    assert acc["balance"] == 5500.0 and acc["equity"] == 5600.0
    assert acc["currency"] == "EUR" and acc["last_synced_at"]
    pos = db.one("SELECT * FROM positions WHERE account_id='ba1' AND broker_ticket='500001'")
    assert pos is not None and pos["volume"] == 0.5 and pos["status"] == "open"
    # bus event emitted (bound to the mirrored account's user)
    evts = db.query("SELECT * FROM events WHERE type='bridge.event'")
    assert any(e["user_id"] == "u1" for e in evts)


def test_events_close_mirror_when_position_vanishes(db, bus):
    db.execute(
        "INSERT INTO broker_accounts(id, user_id, platform, label, login_ref, "
        "status, currency, balance, equity, created_at) "
        "VALUES('ba1','u1','chrono_mt5','MT5 live','10001','connected','USD',0,0,?)",
        (now(),))
    db.execute(
        "INSERT INTO positions(id, user_id, account_id, broker_ticket, symbol, side, "
        "volume, open_price, current_price, profit, status, source, opened_at) "
        "VALUES('p1','u1','ba1','500001','EURUSD','buy',0.5,1.10,1.105,25.0,'open',"
        "'manual',?)", (now(),))
    backend = ChronosBridgeBackend(db, bus)
    backend.post_events("mt5", {"account_ref": "10001", "events": [
        {"type": "positions", "data": {"positions": []}}]})
    pos = db.one("SELECT * FROM positions WHERE id='p1'")
    assert pos["status"] == "closed" and pos["closed_at"]


def test_health_endpoint(client5, db):
    resp = client5.get("/bridges/mt5/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "platform": "mt5", "terminals": 0}
    client5.post("/bridges/mt5/v1/hello", json={"account_login": "10001"})
    assert client5.get("/bridges/mt5/v1/health").json()["terminals"] == 1


def test_server_handlers_never_raise(client5):
    """Garbage payloads get {"ok": false} — never a 500."""
    for garbage in (None, [], {"nope": 1}, {"account_ref": ""}):
        resp = client5.post("/bridges/mt5/v1/poll", json=garbage)
        assert resp.status_code == 200
        assert resp.json()["ok"] is False
    resp = client5.post("/bridges/mt5/v1/hello", json=[1, 2, 3])
    assert resp.status_code == 200 and resp.json()["ok"] is False


# ------------------------------------------------------- client + simulator
async def test_end_to_end_place_partial_close_close(db, bus, settings):
    """THE partial-close proof: place 1.0 lot -> close 0.5 -> verify the
    remaining 0.5 -> full close -> account updated."""
    sim = TerminalSimulator("mt5", db, bus, "E2E-1", settings_obj=settings)
    await sim.hello()
    client = ChronosMT5Client(db, bus, settings)
    ctx = ctx_for("E2E-1")

    # 1. place a market buy — the simulator drives the ack
    task = asyncio.create_task(client.place_order(
        ctx, symbol="EURUSD", side="buy", order_type="market", volume=1.0,
        client_order_id="e2e-coid-1"))
    result = await drive(task, sim)
    assert result.ok, result.detail
    assert result.duplicate is False
    ticket = result.position_ticket
    assert ticket and result.filled_price > 0
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert len(positions) == 1 and positions[0].volume == 1.0

    # 2. partial close: half the volume
    task = asyncio.create_task(
        client.close_position_partial(ctx, ticket, 0.5))
    result2 = await drive(task, sim)
    assert result2.ok, result2.detail
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert len(positions) == 1
    assert abs(positions[0].volume - 0.5) < 1e-9  # half remains open

    # 3. close_position (auto-routes full close) -> flat
    task = asyncio.create_task(client.close_position(ctx, ticket))
    result3 = await drive(task, sim)
    assert result3.ok, result3.detail
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert positions == []

    # 4. account snapshot reflects the realized losses
    account = await client.get_account(ctx)
    assert account.login == "E2E-1"
    assert account.balance < 10_000.0  # deterministic 2bps slippage both ways


async def test_close_position_with_volume_is_partial(db, bus, settings):
    """close_position(ctx, ticket, volume=0.3) must close partially too."""
    sim = TerminalSimulator("mt5", db, bus, "E2E-2", settings_obj=settings)
    await sim.hello()
    client = ChronosMT5Client(db, bus, settings)
    ctx = ctx_for("E2E-2")
    task = asyncio.create_task(client.place_order(
        ctx, symbol="EURUSD", side="sell", order_type="market", volume=1.0))
    res = await drive(task, sim)
    assert res.ok
    await sim.post_events()

    task = asyncio.create_task(client.close_position(ctx, res.position_ticket,
                                                     volume=0.3))
    res2 = await drive(task, sim)
    assert res2.ok and "partial" in res2.detail.lower()
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert abs(positions[0].volume - 0.7) < 1e-9


async def test_dedup_client_order_id(db, bus, settings):
    sim = TerminalSimulator("mt5", db, bus, "E2E-3", settings_obj=settings)
    await sim.hello()
    client = ChronosMT5Client(db, bus, settings)
    ctx = ctx_for("E2E-3")

    task = asyncio.create_task(client.place_order(
        ctx, symbol="EURUSD", side="buy", order_type="market", volume=0.1,
        client_order_id="dedup-once"))
    first = await drive(task, sim)
    assert first.ok and first.duplicate is False

    # same client_order_id again: duplicate, nothing enqueued
    second = await client.place_order(
        ctx, symbol="EURUSD", side="buy", order_type="market", volume=0.1,
        client_order_id="dedup-once")
    assert second.duplicate is True
    assert second.position_ticket == first.position_ticket

    rows = db.query("SELECT COUNT(*) AS n FROM bridge_commands")
    assert rows[0]["n"] == 1  # only ONE command row was ever created


async def test_client_test_connection_ping(db, bus, settings):
    sim = TerminalSimulator("mt5", db, bus, "E2E-4", settings_obj=settings)
    await sim.hello()
    client = ChronosMT5Client(db, bus, settings)
    ctx = ctx_for("E2E-4")
    task = asyncio.create_task(client.test_connection(ctx))
    snap = await drive(task, sim)
    assert snap.login == "E2E-4"

    # a terminal that never answers raises a clean BrokerError (timeout)
    from app.brokers.base import BrokerError
    client2 = ChronosMT5Client(db, bus,
                               SimpleNamespace(bridge_ack_timeout_sec=0.3))
    with pytest.raises(BrokerError):
        await client2.test_connection(ctx_for("GHOST"))


async def test_modify_and_sync_and_history(db, bus, settings):
    sim = TerminalSimulator("mt5", db, bus, "E2E-5", settings_obj=settings)
    await sim.hello()
    client = ChronosMT5Client(db, bus, settings)
    ctx = ctx_for("E2E-5")
    task = asyncio.create_task(client.place_order(
        ctx, symbol="XAUUSD", side="buy", order_type="market", volume=0.5))
    res = await drive(task, sim)
    assert res.ok
    await sim.post_events()

    # modify SL/TP with absolute prices
    task = asyncio.create_task(client.modify_position(
        ctx, res.position_ticket, sl=2290.0, tp=2320.0))
    res2 = await drive(task, sim)
    assert res2.ok, res2.detail
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert positions[0].sl == 2290.0 and positions[0].tp == 2320.0

    # pending order place + cancel (CLOSE on a pending ticket = delete)
    task = asyncio.create_task(client.place_order(
        ctx, symbol="EURUSD", side="buy", order_type="limit", volume=0.2,
        price=1.0500, client_order_id="pend-1"))
    res3 = await drive(task, sim)
    assert res3.ok, res3.detail
    await sim.post_events()
    pendings = await client.list_pending_orders(ctx)
    assert len(pendings) == 1 and pendings[0].order_type == "limit"

    task = asyncio.create_task(client.cancel_pending_order(
        ctx, res3.order_ticket))
    res4 = await drive(task, sim)
    assert res4.ok, res4.detail
    await sim.post_events()
    assert await client.list_pending_orders(ctx) == []

    # history deals served from the terminal snapshot
    from datetime import datetime, timezone
    t0 = int(datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp())
    t1 = int(datetime.now(timezone.utc).timestamp()) + 60
    deals = await client.get_history_deals(ctx, t0, t1)
    assert len(deals) >= 1 and deals[0].symbol == "XAUUSD"


async def test_close_all_and_events_flow(db, bus, settings):
    sim = TerminalSimulator("mt5", db, bus, "E2E-6", settings_obj=settings)
    await sim.hello()
    client = ChronosMT5Client(db, bus, settings)
    backend = ChronosBridgeBackend(db, bus, settings)
    ctx = ctx_for("E2E-6")
    for i, sym in enumerate(("EURUSD", "GBPUSD")):
        task = asyncio.create_task(client.place_order(
            ctx, symbol=sym, side="buy", order_type="market", volume=0.1,
            client_order_id=f"all-{i}"))
        assert (await drive(task, sim)).ok
    await sim.post_events()
    assert len(await client.list_positions(ctx)) == 2

    res = backend.enqueue("mt5", "E2E-6", {"action": "CLOSE_ALL"})
    assert res["ok"]
    await sim.pump()
    await sim.post_events()
    assert await client.list_positions(ctx) == []
    # deals recorded through the events flow
    snap = backend.snapshot("mt5", "E2E-6")
    assert len(snap.get("deals", [])) >= 4  # 2 entries + 2 exits


async def test_mt4_client_netting(db, bus, settings):
    """MT4 simulator: two same-side opens on one symbol net into one ticket."""
    from app.bridges.mt4.simulator import TerminalSimulator as MT4Sim
    sim = MT4Sim("mt4", db, bus, "MT4-1", settings_obj=settings)
    await sim.hello()
    client = ChronosMT4Client(db, bus, settings)
    ctx = ctx_for("MT4-1")

    task = asyncio.create_task(client.place_order(
        ctx, symbol="EURUSD", side="buy", order_type="market", volume=0.5,
        client_order_id="m4-a"))
    r1 = await drive(task, sim)
    assert r1.ok
    task = asyncio.create_task(client.place_order(
        ctx, symbol="EURUSD", side="buy", order_type="market", volume=0.5,
        client_order_id="m4-b"))
    r2 = await drive(task, sim)
    assert r2.ok
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert len(positions) == 1                      # netted: one position
    assert abs(positions[0].volume - 1.0) < 1e-9

    # partial close on MT4 works the same way
    task = asyncio.create_task(client.close_position_partial(
        ctx, positions[0].ticket, 0.5))
    r3 = await drive(task, sim)
    assert r3.ok
    await sim.post_events()
    positions = await client.list_positions(ctx)
    assert abs(positions[0].volume - 0.5) < 1e-9


def test_client_dedup_ring_capacity():
    """The dedup ring keeps only the last 512 client_order_ids."""
    from app.bridges.mt5.client import _COID_RING, _coid_remember
    for i in range(600):
        _coid_remember(f"ring-{i}", f"req-{i}")
    assert len(_COID_RING) == 512
    assert _coid_remember.__module__ == "app.bridges.mt5.client"
    # the newest ids are remembered, the oldest were evicted
    from app.bridges.mt5.client import _COID_SEEN
    assert "ring-599" in _COID_SEEN
    assert "ring-0" not in _COID_SEEN
