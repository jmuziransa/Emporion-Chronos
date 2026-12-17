"""The bridge (Plan §15, D16) — the MT5 fleet over WebSocket + JSON:
terminal registration, the hello/token handshake, the order command loop
(relay -> hub -> EA -> ack -> fill recorded), symbol mapping (§45.3), and
reconciliation against the terminal's own books (§55.1).

The order-loop tests run against a real uvicorn server: the relay blocks
its thread waiting for the EA's ack while the test plays the terminal
over a real WebSocket — exactly the shape production rides."""

import asyncio
import json

import pytest

from app.models.fleet import Machine, MT5Server, Terminal
from app.models.trading import Order, Position


# -- fixtures ---------------------------------------------------------------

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


@pytest.fixture()
def terminal(db, user):
    """A registered machine + terminal with its token (as the API returns
    it — once)."""
    from app.core.security import hash_password
    from app.models.identity import User as _U

    machine = Machine(owner_id=user.id, name="desk-1", fingerprint="fp-123",
                      agent_version="0.1.0")
    db.add(machine)
    db.flush()
    server = MT5Server(name="Chronos-Demo")
    db.add(server)
    db.flush()
    import hashlib
    import secrets

    token = secrets.token_urlsafe(32)
    row = Terminal(machine_id=machine.id, server_id=server.id, login="50412",
                   label="desk terminal", environment="demo",
                   token_hash=hashlib.sha256(token.encode()).hexdigest())
    db.add(row)
    # the mt5 venue + account, linked
    from app.models.trading import Account, Venue

    venue = Venue(slug="mt5", name="MetaTrader 5", kind="mt5", auth_model="token")
    db.add(venue)
    db.flush()
    account = Account(user_id=user.id, venue_id=venue.id, label="mt5-acct",
                      environment="demo", balance=10_000, equity=10_000,
                      api_enabled=True, bots_allowed=True, copying_allowed=True)
    db.add(account)
    db.flush()
    row.account_id = account.id
    row.state = "linked"
    db.commit()
    return {"terminal": row, "token": token, "account": account}


async def _server():
    """A real uvicorn server on a free port (the SSE tests' pattern)."""
    import socket
    import threading

    import uvicorn

    from app.main import app

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started
    return server, thread, port


async def _hello(ws_payload, port):
    import websockets

    ws = await websockets.connect(f"ws://127.0.0.1:{port}/api/fleet/bridge/ws")
    await ws.send(json.dumps(ws_payload))
    return ws


def _terminal_hello(terminal, token):
    return {"type": "hello", "terminal_id": terminal["terminal"].id, "token": token,
            "machine": {"fingerprint": "fp-123", "name": "desk-1", "agent_version": "0.1.0"},
            "server": "Chronos-Demo", "login": terminal["terminal"].login}


# -- registration and link (the fleet API) ----------------------------------

def test_terminal_registration_and_link(client, auth, db, user):
    from app.models.trading import Venue

    db.add(Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                 paper_default=True))
    db.commit()
    resp = client.post("/api/fleet/machines", headers=auth,
                       json={"name": "desk-2", "fingerprint": "fp-xyz", "agent_version": "0.1.0"})
    assert resp.status_code == 201
    machine_id = resp.json()["machine_id"]

    resp = client.post("/api/fleet/terminals", headers=auth, json={
        "machine_id": machine_id, "server": "Broker-Live07", "login": "99123",
        "label": "live desk", "environment": "live"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    token = body["token"]
    assert len(token) >= 32
    terminal_id = body["terminal_id"]

    # the mt5 venue exists and an account can be created on it
    resp = client.post("/api/accounts", headers=auth,
                       json={"label": "mt5 live", "venue": "mt5", "environment": "live"})
    assert resp.status_code == 201
    account_id = resp.json()["id"]

    resp = client.post(f"/api/fleet/terminals/{terminal_id}/link", headers=auth,
                       json={"account_id": account_id})
    assert resp.status_code == 200 and resp.json()["state"] == "linked"

    listing = client.get("/api/fleet/terminals", headers=auth).json()
    row = [t for t in listing if t["id"] == terminal_id][0]
    assert row["online"] is False and row["state"] == "linked"
    assert row["server"] == "Broker-Live07" and row["environment"] == "live"

    # a paper account cannot take a terminal link (§46: the terminal is a
    # transport for mt5-venue accounts)
    resp = client.post("/api/accounts", headers=auth, json={"label": "p", "venue": "paper"})
    paper_id = resp.json()["id"]
    resp = client.post(f"/api/fleet/terminals/{terminal_id}/link", headers=auth,
                       json={"account_id": paper_id})
    assert resp.status_code == 422


def test_offline_terminal_rejects_with_reason(client, auth, db, terminal):
    """A venue that did not answer is a rejection with §45.15's word —
    never a simulated fill (§55.6)."""
    account = terminal["account"]
    resp = client.post(f"/api/accounts/{account.id}/orders", headers=auth, json={
        "instrument": "EURUSD", "side": "buy", "type": "market", "quantity": 0.1,
        "surface": "ticket"})
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["rail"] == "venue"
    assert "not connected" in detail["reason"]
    order = db.query(Order).filter(Order.account_id == account.id).one()
    assert order.status == "rejected"


# -- the bridge loop (real server, real websocket) ---------------------------

@pytest.mark.asyncio
async def test_handshake_token_gates(db, user, terminal):
    server, thread, port = await _server()
    try:
        from app.core.security import create_access_token  # noqa: F401

        # bad token: rejected with the reason, then closed
        ws = await _hello({**_terminal_hello(terminal, "wrong-token"), "terminal_id": 0}, port)
        reply = json.loads(await ws.recv())
        assert reply["type"] == "err" and "token" in reply["error"]
        with pytest.raises(Exception):
            await asyncio.wait_for(ws.recv(), timeout=2.0)

        # a hello with an unknown terminal id: same refusal
        ws = await _hello({**_terminal_hello(terminal, "x"), "terminal_id": 999999}, port)
        reply = json.loads(await ws.recv())
        assert reply["type"] == "err"
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


@pytest.mark.asyncio
async def test_order_loop_through_the_bridge(db, user, terminal):
    """The full loop: relay -> hub -> terminal socket -> EA's ack -> the
    fill recorded, journaled, positioned — with the symbol mapped."""
    server, thread, port = await _server()
    try:
        from app.core.security import create_access_token

        token = create_access_token(user.id)
        ws = await _hello(_terminal_hello(terminal, terminal["token"]), port)
        reply = json.loads(await ws.recv())
        assert reply["type"] == "hello_ok" and reply["heartbeat_s"] == 15

        # the terminal's symbol report: EURUSD.x is the platform's EURUSD
        await ws.send(json.dumps({"type": "symbols", "symbols": [
            {"mt5_symbol": "EURUSD.x", "platform_symbol": "EURUSD",
             "contract_size": 100_000.0, "volume_min": 0.01, "volume_step": 0.01,
             "volume_max": 100.0, "digits": 5, "trade_allowed": True}]}))

        import httpx

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as ac:
            # the order placement blocks in the relay until the EA answers
            task = asyncio.create_task(ac.post(
                f"/api/accounts/{terminal['account'].id}/orders", headers=headers,
                json={"instrument": "EURUSD", "side": "buy", "type": "market",
                      "quantity": 0.5, "surface": "ticket"}))
            command = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
            assert command["type"] == "order" and command["action"] == "place"
            assert command["symbol"] == "EURUSD.x"       # §45.3: the terminal's own name
            assert command["volume"] == 0.5 and command["client_order_id"]

            await ws.send(json.dumps({
                "type": "order_ack", "ref": command["cmd_id"], "ok": True,
                "ticket": "mt5-77321", "status": "filled",
                "fill": {"qty": 0.5, "price": 1.08442}}))
            resp = await asyncio.wait_for(task, timeout=5.0)

        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["status"] == "filled"
        assert body["venue_order_id"] == "mt5-77321"
        assert body["fill"]["truth_label"] == "declared"   # the terminal's word

        position = db.query(Position).filter(
            Position.account_id == terminal["account"].id).one()
        assert position.qty == 0.5 and position.truth_label == "computed"
        await ws.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


@pytest.mark.asyncio
async def test_venue_truth_is_the_terminals_book(db, user, terminal):
    """§55.1: reconciliation pulls the terminal's own positions — the
    platform's record corrects toward them."""
    server, thread, port = await _server()
    try:
        from app.core.security import create_access_token

        token = create_access_token(user.id)
        ws = await _hello(_terminal_hello(terminal, terminal["token"]), port)
        assert json.loads(await ws.recv())["type"] == "hello_ok"
        await ws.send(json.dumps({"type": "symbols", "symbols": [
            {"mt5_symbol": "EURUSD.x", "platform_symbol": "EURUSD", "digits": 5}]}))

        import httpx

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as ac:
            task = asyncio.create_task(ac.post(
                f"/api/accounts/{terminal['account'].id}/reconcile", headers=headers))
            command = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
            assert command["type"] == "positions_req"

            await ws.send(json.dumps({
                "type": "positions", "ref": command["cmd_id"], "ok": True,
                "positions": [{"mt5_symbol": "EURUSD.x", "type": "buy",
                               "volume": 0.8, "price_open": 1.0831}]}))
            resp = await asyncio.wait_for(task, timeout=5.0)

        assert resp.status_code == 200
        body = resp.json()
        assert body["venue_label"] == "declared"
        assert body["positions_corrected"] == 1

        position = db.query(Position).filter(
            Position.account_id == terminal["account"].id).one()
        assert position.qty == 0.8
        assert position.truth_label == "declared"     # the terminal's own word
        await ws.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
