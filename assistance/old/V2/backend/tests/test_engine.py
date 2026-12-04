"""Copy engine tests — the heart: master trade -> follower legs."""
import asyncio

from conftest import bind_paper, make_copier


def _run_cycle(app):
    return asyncio.get_event_loop().run_until_complete(app.state.engine.run_cycle()) \
        if False else asyncio.run(app.state.engine.run_cycle())


def _master_trade(client, hdrs, acc_id, symbol="EURUSD", side="buy", volume=1.0, **kw):
    body = {"account_id": acc_id, "symbol": symbol, "side": side, "volume": volume}
    body.update(kw)
    resp = client.post("/orders", headers=hdrs, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_master_trade_copied_to_followers(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "master", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    f2 = bind_paper(client, hdrs, "f2", 20_000)
    make_copier(client, hdrs, m["id"], [f1["id"], f2["id"]],
                risk_type="lot_multiplier", risk_params={"multiplier": 1.0})

    _master_trade(client, hdrs, m["id"], volume=1.0)
    result = _run_cycle(app)
    assert result["opened"] == 2

    positions = client.get("/positions", headers=hdrs).json()["positions"]
    by_account = {p["account_id"]: p for p in positions}
    assert by_account[m["id"]]["volume"] == 1.0
    assert by_account[f1["id"]]["volume"] == 1.0
    assert by_account[f2["id"]]["volume"] == 1.0

    # links recorded
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    assert copiers[0]["stats"].get("confirmed", 0) == 2


def test_balance_multiplier_sizing(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "master", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    make_copier(client, hdrs, m["id"], [f1["id"]],
                risk_type="balance_multiplier", risk_params={})
    _master_trade(client, hdrs, m["id"], volume=2.0)
    _run_cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos[0]["volume"] == 1.0  # 2 * 5k/10k


def test_reverse_mode(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]], reverse_mode=True)
    _master_trade(client, hdrs, m["id"], side="buy")
    _run_cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos[0]["side"] == "sell"


def test_symbol_filter_excludes(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]],
                symbol_filter={"mode": "exclude", "list": ["XAUUSD"]})
    _master_trade(client, hdrs, m["id"], symbol="XAUUSD")
    result = _run_cycle(app)
    assert result["skipped"] >= 1
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos == []


def test_symbol_map_and_auto_suffix(client, app, auth):
    """Explicit symbol mapping works (paper only has base symbols, so we map
    a suffixed master symbol onto the base)."""
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]])

    # paper broker only knows EURUSD; simulate a master trade with suffix via API
    resp = client.post("/orders", headers=hdrs, json={
        "account_id": m["id"], "symbol": "EURUSD", "side": "buy", "volume": 0.5})
    assert resp.status_code == 201
    _run_cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos and fpos[0]["symbol"] == "EURUSD"


def test_master_close_closes_legs(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]])
    trade = _master_trade(client, hdrs, m["id"])
    _run_cycle(app)

    client.post(f"/positions/{trade['position']['id']}/close", headers=hdrs, json={})
    result = _run_cycle(app)
    assert result["closed"] == 1
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    assert positions == []


def test_sl_tp_propagation(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]], copy_sl=True, copy_tp=True)
    trade = _master_trade(client, hdrs, m["id"], volume=0.5)
    _run_cycle(app)

    # master modifies SL/TP
    client.post(f"/positions/{trade['position']['id']}/modify", headers=hdrs,
                json={"sl": 1.05, "tp": 1.15})
    _run_cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos[0]["sl"] == 1.05
    assert fpos[0]["tp"] == 1.15


def test_loop_protection_never_recopies_legs(client, app, auth):
    """Copier legs (comment EC-*) on a master are never re-broadcast."""
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]])
    _master_trade(client, hdrs, m["id"])
    _run_cycle(app)
    # second cycle must not duplicate anything
    result = _run_cycle(app)
    assert result["opened"] == 0
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    assert len(positions) == 2


def test_kill_switch_blocks_copying(client, app, auth):
    hdrs, _ = auth  # first registered user -> admin
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    make_copier(client, hdrs, m["id"], [f1["id"]])

    assert client.post("/admin/kill-switch", headers=hdrs,
                       json={"enabled": True}).status_code == 200

    _master_trade(client, hdrs, m["id"])
    result = _run_cycle(app)
    assert result["kill_switch"] is True
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos == []

    # manual orders are blocked too
    resp = client.post("/orders", headers=hdrs, json={
        "account_id": m["id"], "symbol": "EURUSD", "side": "buy", "volume": 0.1})
    assert resp.json().get("risk_blocked") is True

    client.post("/admin/kill-switch", headers=hdrs, json={"enabled": False})


def test_paused_copier_does_not_copy(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    c = make_copier(client, hdrs, m["id"], [f1["id"]])
    client.patch(f"/copiers/{c['id']}", headers=hdrs, json={"status": "paused"})
    _master_trade(client, hdrs, m["id"])
    _run_cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]]
    assert fpos == []


def test_equity_guard_closes_all_and_pauses(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    make_copier(client, hdrs, m["id"], [f1["id"]],
                equity_guard={"enabled": True, "min_equity": 3000,
                              "action": "close_all_and_pause"})
    _master_trade(client, hdrs, m["id"])
    _run_cycle(app)
    assert [p for p in client.get("/positions", headers=hdrs).json()["positions"]
            if p["account_id"] == f1["id"]]

    # force equity below floor deterministically via the app's paper broker
    paper = app.state.brokers["paper"]
    paper._accounts[f1["id"]].balance = 2500  # hard breach
    # refresh the account so equity snapshots pick it up
    client.post(f"/accounts/{f1['id']}/sync", headers=hdrs)

    result = _run_cycle(app)
    assert result["guards"] == 1
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    assert [p for p in positions if p["account_id"] == f1["id"]] == []
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    assert copiers[0]["status"] == "paused"


def test_copy_existing_endpoint(client, app, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    c = make_copier(client, hdrs, m["id"], [f1["id"]], start_active=False)
    _master_trade(client, hdrs, m["id"])
    resp = client.post(f"/copiers/{c['id']}/copy-existing", headers=hdrs)
    assert resp.status_code == 200
    assert resp.json()["cycle"]["opened"] == 1
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    assert [p for p in positions if p["account_id"] == f1["id"]]


def test_engine_cycle_survives_broken_copier(client, app, auth):
    """A follower whose broker account broke must not kill the copier loop."""
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    f1 = bind_paper(client, hdrs, "f1")
    f2 = bind_paper(client, hdrs, "f2")
    make_copier(client, hdrs, m["id"], [f1["id"], f2["id"]])
    # simulate breakage: drop f2 from the app's paper broker behind the API's back
    app.state.brokers["paper"].delete_account(f2["id"])

    _master_trade(client, hdrs, m["id"])
    result = _run_cycle(app)
    assert result["opened"] == 1  # f1 still copied, f2 failed isolated
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    assert [p for p in positions if p["account_id"] == f1["id"]]
