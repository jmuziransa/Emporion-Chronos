"""Copier CRUD tests — TradersConnect-parity configuration surface."""
import pytest
from conftest import bind_paper, make_copier


def _accounts(client, hdrs, n=2, balances=(10_000, 5_000)):
    out = []
    for i in range(n):
        out.append(bind_paper(client, hdrs, f"acc{i}", balances[i] if i < len(balances) else 10_000))
    return out


def test_create_and_get(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]],
                    symbol_filter={"mode": "include", "list": ["EURUSD"]},
                    trading_hours=[{"days": [0, 1, 2, 3, 4], "from": "07:00", "to": "20:00"}],
                    equity_guard={"enabled": True, "min_equity": 4000,
                                  "max_daily_loss_pct": 5, "action": "pause"},
                    reverse_mode=True, copy_pending=True, custom_comment="EC",
                    copy_expiry_min=30)
    assert c["status"] == "active"
    assert c["risk_type"] == "lot_multiplier"
    assert c["symbol_filter"]["mode"] == "include"
    assert len(c["trading_hours"]) == 1
    assert c["equity_guard"]["enabled"] is True
    assert c["reverse_mode"] is True
    assert c["followers"][0]["account_id"] == f["id"]

    got = client.get(f"/copiers/{c['id']}", headers=hdrs).json()["copier"]
    assert got["name"] == "Test Copier"


def test_validation_missing_master(client, auth):
    hdrs, _ = auth
    f = bind_paper(client, hdrs, "f")
    resp = client.post("/copiers", headers=hdrs, json={
        "name": "X", "master_account_id": "nope", "risk_type": "fixed_lot",
        "risk_params": {"lot": 0.1}, "followers": [{"account_id": f["id"]}]})
    assert resp.status_code == 404


def test_validation_bad_risk_type(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    resp = client.post("/copiers", headers=hdrs, json={
        "name": "X", "master_account_id": m["id"], "risk_type": "wonder_lots",
        "risk_params": {}, "followers": [{"account_id": f["id"]}]})
    assert resp.status_code == 400


def test_validation_master_eq_follower(client, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "m")
    resp = client.post("/copiers", headers=hdrs, json={
        "name": "X", "master_account_id": m["id"], "risk_type": "fixed_lot",
        "risk_params": {"lot": 0.1}, "followers": [{"account_id": m["id"]}]})
    assert resp.status_code == 400
    assert "must differ" in resp.json()["detail"]


def test_validation_risk_params(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    for rt, params in [("fixed_lot", {}), ("lot_multiplier", {"multiplier": 0}),
                       ("fixed_balance_multiplier", {"balance_per_lot": 0}),
                       ("risk_percent", {"risk_percent": 0})]:
        resp = client.post("/copiers", headers=hdrs, json={
            "name": "X", "master_account_id": m["id"], "risk_type": rt,
            "risk_params": params, "followers": [{"account_id": f["id"]}]})
        assert resp.status_code == 400, rt


def test_pause_resume_and_patch(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]])
    resp = client.patch(f"/copiers/{c['id']}", headers=hdrs, json={"status": "paused"})
    assert resp.json()["copier"]["status"] == "paused"
    resp = client.patch(f"/copiers/{c['id']}", headers=hdrs, json={
        "status": "active", "risk_params": {"multiplier": 0.5}})
    assert resp.json()["copier"]["status"] == "active"
    assert resp.json()["copier"]["risk_params"]["multiplier"] == 0.5


def test_delete_copier(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]])
    assert client.delete(f"/copiers/{c['id']}", headers=hdrs).status_code == 200
    assert client.get(f"/copiers/{c['id']}", headers=hdrs).status_code == 404


def test_isolation_between_users(client, auth, auth2):
    hdrs, _ = auth
    m, f = bind_paper(client, hdrs, "m"), bind_paper(client, hdrs, "f")
    c = make_copier(client, hdrs, m["id"], [f["id"]])
    assert client.get(f"/copiers/{c['id']}", headers=auth2[0]).status_code == 404
    assert client.get("/copiers", headers=auth2[0]).json()["copiers"] == []


def test_copier_logs_endpoint(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]])
    resp = client.get(f"/copiers/{c['id']}/logs", headers=hdrs)
    assert resp.status_code == 200
    assert isinstance(resp.json()["logs"], list)
