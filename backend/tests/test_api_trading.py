"""API surface tests for Phase 1b: the venue catalog, §44.2's attestations,
the ticket's order path end to end through HTTP (§48 + §35.2), §48.9's
rejection catalog, D8's kill switch, and the §35.3 account stream."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def paper_venue(db):
    from app.models.trading import Venue

    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none", paper_default=True)
    db.add(v)
    db.commit()
    return v


def _seed_price(hot, instrument="EURUSD", price=1.0843):
    from app.data import make_tick

    hot.push_tick(instrument, make_tick(instrument, 1_700_000_000_000,
                                        bid=price - 0.00005, ask=price + 0.00005).to_dict())


def _connect_account(client, auth, label="ticket-1"):
    resp = client.post("/api/accounts", headers=auth,
                       json={"label": label, "venue": "paper", "environment": "paper"})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _attest(client, auth, account_id, **flags):
    resp = client.patch(f"/api/accounts/{account_id}", headers=auth,
                        json={"attestations": flags})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _order(client, auth, account_id, **overrides):
    body = {"instrument": "EURUSD", "side": "buy", "type": "market", "quantity": 1.0}
    body.update(overrides)
    return client.post(f"/api/accounts/{account_id}/orders", headers=auth, json=body)


# -- the venue catalog (§45.2) -------------------------------------------------

def test_venues_list_capability(client, auth, paper_venue):
    venues = client.get("/api/venues", headers=auth).json()
    assert [v["slug"] for v in venues] == ["paper"]
    paper = venues[0]
    assert paper["paper_default"] is True and paper["kind"] == "paper"
    decl = paper["capability"]
    assert decl["order_types"] == ["market", "limit", "stop"]
    # §55.6: the declaration says what the venue does. Paper implements
    # neither OCO, trailing stops nor partial closes, and used to advertise
    # "emulated" for all three — a truth-label violation the ticket could not
    # see. The declaration is honest now, and the ticket greys them out.
    assert decl["oco"] == "absent" and decl["trailing_stops"] == "absent"
    assert decl["partial_close"] is False
    assert decl["paper_default"] is True


# -- §44.2: connect, attest, disconnect ---------------------------------------

def test_account_read_only_until_attested(client, auth, db, paper_venue, hot):
    account = _connect_account(client, auth)
    assert account["attestations"] == {"api_enabled": False, "bots_allowed": False,
                                       "copying_allowed": False}
    assert account["environment"] == "paper"

    _seed_price(hot)
    # read-only until attested: the disable-and-say-why rule as an HTTP verdict
    resp = _order(client, auth, account["id"])
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert detail["rail"] == "attestation" and "API trading" in detail["reason"]
    assert detail["remedy"]  # §48.9: a rejection without a remedy is a dead end

    _attest(client, auth, account["id"], api_enabled=True)
    resp = _order(client, auth, account["id"])
    assert resp.status_code == 201, resp.text

    # the attestation is timestamped in the audit stream (§44.2)
    from app.engines.relay import verify_chain
    assert verify_chain(db)
    kinds = [e.kind for e in db.query(__import__("app.models.trading", fromlist=["RelayEvent"]).RelayEvent).all()]
    assert "attestation" in kinds


def test_surface_attestations_gate_surfaces(client, auth, paper_venue, hot):
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    _seed_price(hot)
    # bots need their own attestation (§44.2)
    resp = _order(client, auth, account["id"], surface="bot")
    assert resp.status_code == 403
    assert resp.json()["detail"]["rail"] == "attestation"
    _attest(client, auth, account["id"], bots_allowed=True)
    resp = _order(client, auth, account["id"], surface="bot")
    assert resp.status_code == 201


def test_disconnect_drops_to_read_only(client, auth, paper_venue, hot):
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    resp = client.delete(f"/api/accounts/{account['id']}", headers=auth)
    assert resp.status_code == 204
    listing = client.get("/api/accounts", headers=auth).json()
    assert listing[0]["attestations"]["api_enabled"] is False


# -- the ticket's path (§48.4's journey over HTTP) ----------------------------

def test_ticket_order_end_to_end(client, auth, db, paper_venue, hot):
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    _seed_price(hot)

    resp = _order(client, auth, account["id"], surface="ticket")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "filled"
    assert body["fill"]["truth_label"] == "simulated"     # §55.6: paper says simulated
    assert len(body["rails"]) == 7 and all(r["passed"] for r in body["rails"])

    # the seven rails ran in the fixed order (§48.2)
    assert [r["rail"] for r in body["rails"]] == [
        "allowlist", "position_cap", "daily_loss", "duplicate", "hours", "ceiling", "kill_switch"]

    orders = client.get(f"/api/accounts/{account['id']}/orders", headers=auth).json()
    assert orders[0]["status"] == "filled" and orders[0]["surface"] == "ticket"

    positions = client.get(f"/api/accounts/{account['id']}/positions", headers=auth).json()
    assert positions[0]["instrument"] == "EURUSD" and positions[0]["qty"] == 1.0
    assert "truth_label" in positions[0]                       # §55.6: labeled

    fills = client.get(f"/api/accounts/{account['id']}/fills", headers=auth).json()
    assert fills[0]["price"] > 1.0843                          # mid worse by slippage

    # §17.1: the journal auto-fed in the same motion
    journal = client.get("/api/journal", headers=auth).json()
    assert journal[0]["instrument"] == "EURUSD" and journal[0]["source"] == "auto"

    # the audit chain tells the whole biography (§48.8)
    from app.engines.relay import verify_chain
    assert verify_chain(db)


def test_limit_order_cancel(client, auth, paper_venue, hot):
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    _seed_price(hot)

    resp = _order(client, auth, account["id"], type="limit", limit_price=1.0000)
    assert resp.status_code == 201 and resp.json()["status"] == "working"
    order_id = resp.json()["order_id"]

    cancel = client.post(f"/api/orders/{order_id}/cancel", headers=auth)
    assert cancel.status_code == 200 and cancel.json()["cancelled"] is True
    assert client.get(f"/api/accounts/{account['id']}/orders", headers=auth
                      ).json()[0]["status"] == "cancelled"


def test_cancel_racing_fill_resolves_by_venue_truth(client, auth, paper_venue, hot):
    """§48.7: the market order already filled — the cancel reports
    too-late-with-fill and the fill stands."""
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    _seed_price(hot)
    resp = _order(client, auth, account["id"])
    assert resp.json()["status"] == "filled"
    cancel = client.post(f"/api/orders/{resp.json()['order_id']}/cancel", headers=auth)
    assert cancel.status_code == 200
    assert cancel.json()["too_late_with_fill"] is True


# -- §48.9's rejection catalog over HTTP ---------------------------------------

def test_rejection_catalog_carries_rail_reason_remedy(client, auth, paper_venue, hot):
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    _seed_price(hot)

    # rail verdicts, not opaque errors: position cap zeroed rejects entries
    resp = client.patch(f"/api/accounts/{account['id']}", headers=auth,
                        json={"rails": {"max_open_positions": 0}})
    assert resp.status_code == 200
    resp = _order(client, auth, account["id"])
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["rail"] == "position_cap" and detail["remedy"]

    # duplicate client order ids never place twice (§28.1)
    resp = client.patch(f"/api/accounts/{account['id']}", headers=auth,
                        json={"rails": {"max_open_positions": 5}})
    first = _order(client, auth, account["id"], client_order_id="retry-once-001")
    assert first.status_code == 201
    second = _order(client, auth, account["id"], client_order_id="retry-once-001")
    assert second.status_code == 422
    assert second.json()["detail"]["rail"] == "duplicate"
    orders = client.get(f"/api/accounts/{account['id']}/orders", headers=auth).json()
    # the replayed intent never got a second order row: one row per client
    # order id — the rejected first attempt also keeps its row (§48.8's
    # biography: a rejection is recorded, not discarded)
    retry_rows = [o for o in orders if o["client_order_id"] == "retry-once-001"]
    assert len(retry_rows) == 1 and retry_rows[0]["status"] == "filled"


# -- the risk calculator (§35.2) ------------------------------------------------

def test_risk_calculator_worked_example(client, auth, paper_venue):
    """The plan's numbers, over the API the ticket calls: 0.6667 raw floors
    to 0.66 lots, risking $99 of the $100 budget."""
    account = _connect_account(client, auth)
    resp = client.post(f"/api/accounts/{account['id']}/risk-calculator", headers=auth,
                       json={"equity": 10_000.0, "risk_pct": 1.0, "stop_pips": 15.0,
                             "pip_value_per_lot": 10.0, "contract_size": 100_000.0,
                             "lot_step": 0.01, "price": 1.08432, "leverage": 30.0})
    assert resp.status_code == 200
    body = resp.json()
    assert abs(body["raw_lots"] - 0.6667) < 0.0001
    assert body["lots"] == 0.66
    assert body["risk_at_fill"] == 99.0 <= body["risk_usd"]
    assert abs(body["notional"] - 71_565) < 1.0
    assert abs(body["margin"] - 2_386) < 1.0
    assert body["floored"] is True


def test_risk_calculator_defaults_to_account_equity(client, auth, paper_venue):
    account = _connect_account(client, auth)   # default equity 100_000
    resp = client.post(f"/api/accounts/{account['id']}/risk-calculator", headers=auth,
                       json={"stop_pips": 15.0})
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_usd"] == 1_000.0          # 1% of the account's equity
    assert body["account_equity_used"] is True


# -- the kill switch (§26.1, D8) -------------------------------------------------

def test_kill_switch_stop_intents_and_flatten(client, auth, db, paper_venue, hot):
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    _seed_price(hot)
    assert _order(client, auth, account["id"]).status_code == 201

    # switch one: stop new intents — one tap
    resp = client.post("/api/kill", headers=auth, json={
        "level": "account", "scope_id": account["id"], "stop_intents": True,
        "reason": "post-news cooldown"})
    assert resp.status_code == 201 and resp.json()["stop_intents"] is True
    rejected = _order(client, auth, account["id"])
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["rail"] == "kill_switch"

    # switch two: flatten everything in scope — one tap, effective now
    resp = client.post("/api/kill", headers=auth, json={
        "level": "account", "scope_id": account["id"], "flatten": True})
    assert resp.status_code == 201
    assert resp.json()["positions_flattened"] == 1
    positions = client.get(f"/api/accounts/{account['id']}/positions", headers=auth).json()
    assert positions == []

    # both switches visible, with their reason
    state = client.get("/api/kill", headers=auth).json()["switches"]
    assert state[0]["stop_intents"] and state[0]["flatten"]
    assert state[0]["reason"] == "post-news cooldown"

    # release is as deliberate as setting (§24.1's fail-safe lifts only on purpose)
    resp = client.post("/api/kill/clear", headers=auth, json={
        "level": "account", "scope_id": account["id"]})
    assert resp.status_code == 200
    assert _order(client, auth, account["id"]).status_code == 201


def test_kill_switch_state_survives_restart(client, auth, db, user, paper_venue, hot):
    """D8: table state, not process state — a fresh session sees the same
    kill (and a kill-switch-on crash stays killed, §24.1).

    The platform scope is an operator action (it halts every user), so the
    user is promoted for this test; an ordinary account's control is the
    account scope, covered in the neighbouring test.
    """
    user.is_operator = True
    db.commit()
    account = _connect_account(client, auth)
    _attest(client, auth, account["id"], api_enabled=True)
    resp = client.post("/api/kill", headers=auth, json={
        "level": "platform", "stop_intents": True, "reason": "flash crash"})
    assert resp.status_code == 201
    from app.core.db import SessionLocal
    from app.models.trading import KillSwitch as KS
    with SessionLocal() as fresh:
        row = fresh.query(KS).filter_by(level="platform").one()
        assert row.stop_intents is True and row.reason == "flash crash"


# -- the account stream (§35.3) ---------------------------------------------------

@pytest.mark.asyncio
async def test_account_stream_carries_fills(db, user, paper_venue, hot):
    """The panels' live feed, end to end through a real server: a fill lands
    on the SSE stream as it happens."""
    import asyncio
    import socket
    import threading

    import httpx
    import uvicorn

    from app.core.security import create_access_token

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

    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as ac:
            resp = await ac.post("/api/accounts", headers=headers,
                                 json={"label": "stream-1", "venue": "paper"})
            account_id = resp.json()["id"]
            await ac.patch(f"/api/accounts/{account_id}", headers=headers,
                           json={"attestations": {"api_enabled": True}})

            async def read_stream() -> dict | None:
                async with ac.stream("GET", f"/api/accounts/{account_id}/stream",
                                     headers=headers) as stream:
                    assert stream.status_code == 200
                    async for line in stream.aiter_lines():
                        if line.startswith("data:"):
                            payload = json.loads(line[5:].strip())
                            if "event" in payload:   # skip the open handshake
                                return payload
                return None

            reader = asyncio.create_task(read_stream())
            await asyncio.sleep(0.5)  # let the stream connect + subscribe
            _seed_price(hot)
            resp = await ac.post(f"/api/accounts/{account_id}/orders", headers=headers,
                                 json={"instrument": "EURUSD", "side": "buy",
                                       "type": "market", "quantity": 1.0})
            assert resp.status_code == 201
            payload = await asyncio.wait_for(reader, timeout=5.0)
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)

    assert payload is not None
    assert payload["event"] in ("fill", "placed")
    if payload["event"] == "fill":
        assert payload["truth_label"] == "simulated"
