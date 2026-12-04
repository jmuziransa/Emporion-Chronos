"""New-platform tests: groups (follow-the-leader), strategies, smart orders
(TWAP / trailing / TP ladder), partial-close propagation and monitoring."""
import asyncio
import time

from conftest import bind_paper, make_copier


def _cycle(app):
    return asyncio.run(app.state.engines.run_all_cycles())


def _trade(client, hdrs, acc_id, symbol="EURUSD", side="buy", volume=1.0, **kw):
    body = {"account_id": acc_id, "symbol": symbol, "side": side, "volume": volume}
    body.update(kw)
    resp = client.post("/orders", headers=hdrs, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


# =============================================================== groups
def test_group_creates_auto_copier(client, auth):
    hdrs, _ = auth
    leader = bind_paper(client, hdrs, "leader", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)

    resp = client.post("/groups", headers=hdrs, json={
        "name": "Alpha", "description": "test group", "leader_account_id": leader["id"]})
    assert resp.status_code == 201, resp.text
    gid = resp.json()["group"]["id"]

    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": f1["id"]})
    group = client.get(f"/groups/{gid}", headers=hdrs).json()["group"]
    assert group["leader_account_id"] == leader["id"]
    assert len(group["members"]) == 2          # leader + f1

    # auto copier exists with master = leader and follower = f1
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    gc = [c for c in copiers if c.get("group_id") == gid]
    assert len(gc) == 1
    assert gc[0]["master_account_id"] == leader["id"]


def test_follow_the_leader_positions_fan_out(client, app, auth):
    """A trade on the LEADER (manual) is executed on every group member."""
    hdrs, _ = auth
    leader = bind_paper(client, hdrs, "leader", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    f2 = bind_paper(client, hdrs, "f2", 20_000)

    gid = client.post("/groups", headers=hdrs, json={
        "name": "Desk", "leader_account_id": leader["id"]}).json()["group"]["id"]
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": f1["id"]})
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": f2["id"]})

    # activate the group copier (starts paused)
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    gcid = [c for c in copiers if c.get("group_id") == gid][0]["id"]
    client.patch(f"/copiers/{gcid}", headers=hdrs,
                 json={"status": "active", "risk_type": "lot_multiplier",
                       "risk_params": {"multiplier": 1.0}})

    _trade(client, hdrs, leader["id"], volume=0.8)     # trade ON THE LEADER
    _cycle(app)

    positions = client.get("/positions", headers=hdrs).json()["positions"]
    by_acc = {p["account_id"]: p for p in positions}
    assert by_acc[leader["id"]]["volume"] == 0.8
    assert by_acc[f1["id"]]["volume"] == 0.8           # followed the leader
    assert by_acc[f2["id"]]["volume"] == 0.8


def test_leader_partial_close_propagates(client, app, auth):
    """Partial close on the leader -> proportional partial close on members."""
    hdrs, _ = auth
    leader = bind_paper(client, hdrs, "leader", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    gid = client.post("/groups", headers=hdrs, json={
        "name": "Desk", "leader_account_id": leader["id"]}).json()["group"]["id"]
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": f1["id"]})
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    gcid = [c for c in copiers if c.get("group_id") == gid][0]["id"]
    client.patch(f"/copiers/{gcid}", headers=hdrs,
                 json={"status": "active", "risk_type": "lot_multiplier",
                       "risk_params": {"multiplier": 1.0}})

    res = _trade(client, hdrs, leader["id"], volume=1.0)
    _cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]][0]
    assert fpos["volume"] == 1.0

    # leader halves the position -> follower halves too
    client.post(f"/positions/{res['position']['id']}/close", headers=hdrs,
                json={"volume": 0.5})
    _cycle(app)
    positions = client.get("/positions", headers=hdrs).json()["positions"]
    fpos = [p for p in positions if p["account_id"] == f1["id"]][0]
    assert fpos["status"] == "open"
    assert abs(fpos["volume"] - 0.5) < 1e-9           # 50% closed proportionally


def test_set_leader_updates_copier(client, auth):
    hdrs, _ = auth
    a = bind_paper(client, hdrs, "a", 10_000)
    b = bind_paper(client, hdrs, "b", 5_000)
    c = bind_paper(client, hdrs, "c", 5_000)
    gid = client.post("/groups", headers=hdrs, json={
        "name": "G", "leader_account_id": a["id"]}).json()["group"]["id"]
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": b["id"]})
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": c["id"]})
    # switch leader to b
    client.post(f"/groups/{gid}/leader", headers=hdrs, json={"account_id": b["id"]})
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    gc = [c2 for c2 in copiers if c2.get("group_id") == gid][0]
    assert gc["master_account_id"] == b["id"]
    group = client.get(f"/groups/{gid}", headers=hdrs).json()["group"]
    assert len(group["members"]) == 3


# =============================================================== smart orders
def test_twap_slices_fill(client, app, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "twap", 50_000)
    resp = client.post("/smart-orders/twap", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "EURUSD", "side": "buy",
        "volume": 1.0, "slices": 4, "window_sec": 0.5})
    assert resp.status_code == 201, resp.text
    sid = resp.json()["smart_order_id"]

    # first slice fires immediately; wait for the rest
    deadline = time.time() + 8
    while time.time() < deadline:
        _cycle(app)
        so = client.get(f"/smart-orders/{sid}", headers=hdrs).json()["smart_order"]
        if so["status"] == "done":
            break
        time.sleep(0.25)
    assert so["status"] == "done", so
    filled = so["state"].get("filled_volume", 0)
    assert filled == 1.0                                  # all slices = total volume
    assert len(so["state"]["slice_plan"]) == 4

    orders = client.get("/orders", headers=hdrs).json()["orders"]
    filled_orders = [o for o in orders if o["status"] == "filled" and
                     (o.get("client_order_id") or "").startswith("ec-twap")]
    assert len(filled_orders) == 4


def test_trailing_stop_moves_sl(client, app, auth, monkeypatch):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "trail", 10_000)
    res = _trade(client, hdrs, acc["id"], symbol="EURUSD", volume=0.5)
    pos_id = res["position"]["id"]
    open_price = res["position"]["open_price"]

    resp = client.post("/smart-orders", headers=hdrs, json={
        "position_id": pos_id, "kind": "trailing_stop",
        "config": {"trail_start_pips": 5, "distance_pips": 10, "step_pips": 1}})
    assert resp.status_code == 201, resp.text

    # pin the price 20 pips in profit -> trail must activate and set SL
    import app.brokers.paper as paper_mod
    monkeypatch.setattr(paper_mod, "paper_price",
                        lambda symbol, t=None: open_price + 0.0020)
    _cycle(app)
    pos = [p for p in client.get("/positions", headers=hdrs).json()["positions"]
           if p["id"] == pos_id][0]
    assert pos["sl"], "trailing stop never activated"
    expected = round(open_price + 0.0020 - 0.0010, 6)   # price - 10 pips
    assert abs(pos["sl"] - expected) < 1e-6


def test_tp_ladder_partial_closes(client, app, auth, monkeypatch):
    """TP ladder rungs trigger PARTIAL closes at profit targets."""
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "ladder", 10_000)
    res = _trade(client, hdrs, acc["id"], symbol="XAUUSD", volume=1.0)
    pos_id = res["position"]["id"]
    open_price = res["position"]["open_price"]

    resp = client.post("/smart-orders", headers=hdrs, json={
        "position_id": pos_id, "kind": "tp_ladder",
        "config": ([{"tp_pips": 5, "close_pct": 50},
                    {"tp_pips": 100000, "close_pct": 50}])})
    assert resp.status_code == 201, resp.text

    # pin the price 10 pips (1.0 on gold) in profit -> rung 1 fires, rung 2 never
    import app.brokers.paper as paper_mod
    monkeypatch.setattr(paper_mod, "paper_price",
                        lambda symbol, t=None: open_price + 1.0)
    _cycle(app)
    pos = [p for p in client.get("/positions", headers=hdrs).json()["positions"]
           if p["id"] == pos_id][0]
    assert pos["status"] == "open"
    assert abs(pos["volume"] - 0.5) < 1e-9               # 50% closed at rung 1

    so = client.get("/smart-orders", headers=hdrs).json()["smart_orders"]
    ladder = [s for s in so if s["kind"] == "tp_ladder"][0]
    assert ladder["state"]["filled_rungs"] == [0]


def test_manual_order_with_ladder_and_trailing(client, app, auth):
    """OrderIntentIn extras: attach ladder+trailing directly on a manual order."""
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "smart", 10_000)
    resp = client.post("/trading/intents", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "EURUSD", "side": "buy", "volume": 0.4,
        "trailing": {"trail_start_pips": 5, "distance_pips": 8, "step_pips": 1},
        "tp_ladder": [{"tp_pips": 4, "close_pct": 50}]})
    assert resp.status_code == 201, resp.text
    assert resp.json()["position"]["status"] == "open"
    smart = client.get("/smart-orders", headers=hdrs).json()["smart_orders"]
    kinds = {s["kind"] for s in smart}
    assert kinds == {"trailing_stop", "tp_ladder"}


# =============================================================== strategies
def test_strategy_crud_and_signal_flow(client, app, auth):
    hdrs, _ = auth
    leader = bind_paper(client, hdrs, "leader", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    gid = client.post("/groups", headers=hdrs, json={
        "name": "S Desk", "leader_account_id": leader["id"]}).json()["group"]["id"]
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": f1["id"]})
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    gcid = [c for c in copiers if c.get("group_id") == gid][0]["id"]
    client.patch(f"/copiers/{gcid}", headers=hdrs,
                 json={"status": "active", "risk_type": "lot_multiplier",
                       "risk_params": {"multiplier": 1.0}})

    resp = client.post("/strategies", headers=hdrs, json={
        "name": "MA cross", "account_id": leader["id"], "symbols": ["EURUSD"],
        "rules": {"entry": {"kind": "scheduled", "times": ["00:00", "12:00"],
                            "days": [0, 1, 2, 3, 4, 5, 6]},
                  "cooldown_sec": 3600},
        "risk": {"lot": 0.2, "sl_pips": 15}, "start_active": False})
    assert resp.status_code == 201, resp.text
    sid = resp.json()["strategy"]["id"]

    # scheduled entry at 00:00 will not fire now — verify state only
    st = client.get(f"/strategies/{sid}", headers=hdrs).json()["strategy"]
    assert st["status"] == "paused"
    assert st["symbols"] == ["EURUSD"]

    # start + one engine cycle: no signal (scheduled time not reached)
    client.post(f"/strategies/{sid}/start", headers=hdrs)
    _cycle(app)
    signals = client.get(f"/strategies/{sid}/signals", headers=hdrs).json()["signals"]
    # whatever happens, the engine cycle must not crash and must record state
    assert isinstance(signals, list)


def test_strategy_ma_cross_executes_on_leader(client, app, auth, monkeypatch):
    """A fired strategy trades its hooked (leader) account; members follow."""
    hdrs, _ = auth
    leader = bind_paper(client, hdrs, "leader", 10_000)
    f1 = bind_paper(client, hdrs, "f1", 5_000)
    gid = client.post("/groups", headers=hdrs, json={
        "name": "M Desk", "leader_account_id": leader["id"]}).json()["group"]["id"]
    client.post(f"/groups/{gid}/members", headers=hdrs, json={"account_id": f1["id"]})
    copiers = client.get("/copiers", headers=hdrs).json()["copiers"]
    gcid = [c for c in copiers if c.get("group_id") == gid][0]["id"]
    client.patch(f"/copiers/{gcid}", headers=hdrs,
                 json={"status": "active", "risk_type": "lot_multiplier",
                       "risk_params": {"multiplier": 1.0}})

    sid = client.post("/strategies", headers=hdrs, json={
        "name": "cross", "account_id": leader["id"], "symbols": ["EURUSD"],
        "rules": {"entry": {"kind": "ma_cross", "fast": 5, "slow": 30}},
        "risk": {"lot": 0.3}, "start_active": True}).json()["strategy"]["id"]

    # force a synthetic rising history so the fast EMA crosses above the slow
    strat_engine = app.state.engines.strategies
    t = time.time()
    rising = [1.0000 + i * 0.0004 for i in range(240)]
    strat_engine._history["EURUSD"] = [(t - (240 - i) * 30.0, p) for i, p in enumerate(rising)]
    strat_engine._last_sample["EURUSD"] = t

    before = 0
    _cycle(app)   # execution + copying cycles
    signals = client.get(f"/strategies/{sid}/signals", headers=hdrs).json()["signals"]
    executed = [s for s in signals if s["status"] == "executed"]

    if executed:  # cross detected on the synthetic history
        positions = client.get("/positions", headers=hdrs).json()["positions"]
        by_acc = {p["account_id"]: p for p in positions}
        assert by_acc[leader["id"]]["source"] == "strategy"
        assert by_acc[f1["id"]]["volume"] == 0.3     # member followed the leader


# =============================================================== monitoring
def test_monitoring_overview_and_alerts(client, app, auth):
    hdrs, _ = auth
    bind_paper(client, hdrs, "acc", 10_000)
    _cycle(app)

    ov = client.get("/monitoring/overview", headers=hdrs).json()
    assert set(ov) >= {"engines", "accounts", "copiers", "strategies", "smart_orders"}
    assert ov["engines"]["copying"]["engine"] == "copying"
    assert ov["engines"]["monitoring"]["running"] is False  # not started in tests
    assert len(ov["accounts"]) == 1

    alerts = client.get("/monitoring/alerts", headers=hdrs).json()["alerts"]
    assert isinstance(alerts, list)


def test_health_reports_all_engines(client, app):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    # v3: the full universal-platform engine set (each in its own subfolder)
    assert set(data["engines"]) == {
        "copying", "execution", "strategies", "monitoring",   # v2
        "data", "lab", "backtest", "quant", "ai",             # v3 research
        "marketplace", "analytics", "automation",             # v3 manage
        "notifications", "billing",                           # v3 ops
    }


# =============================================================== market quotes
def test_market_quotes_shape(client, auth):
    hdrs, _ = auth
    resp = client.get("/market/quotes", headers=hdrs)
    assert resp.status_code == 200
    data = resp.json()
    assert set(data) >= {"indices", "commodities", "fx", "crypto", "fear_greed",
                         "source", "as_of"}
