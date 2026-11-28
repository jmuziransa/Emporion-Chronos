"""Accounts tests: bind / list (masked) / sync / delete / isolation."""
from conftest import bind_paper


def test_bind_and_list_paper(client, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "My Paper", 5000)
    assert acc["platform"] == "paper"
    assert acc["balance"] == 5000
    assert acc["equity"] == 5000
    assert acc["status"] == "connected"

    listed = client.get("/accounts", headers=hdrs).json()["accounts"]
    assert len(listed) == 1
    assert listed[0]["label"] == "My Paper"


def test_bind_unsupported_platform(client, auth):
    resp = client.post("/accounts", headers=auth[0], json={
        "platform": "mt4", "label": "X", "credentials": {}})
    assert resp.status_code == 400
    assert "unsupported platform" in resp.json()["detail"]


def test_bind_mt5_unreachable_flags_error(client, auth):
    """MT5 bind with unreachable mt5-httpapi still binds, flagged status=error."""
    resp = client.post("/accounts", headers=auth[0], json={
        "platform": "mt5", "label": "MT5 Demo",
        "credentials": {"broker": "mybroker", "account": "main",
                        "token": "t", "base_url": "http://127.0.0.1:1"}})
    assert resp.status_code == 201
    assert resp.json()["account"]["status"] == "error"


def test_credentials_encrypted_at_rest(client, auth, app):
    hdrs, user = auth
    acc = bind_paper(client, hdrs, "Paper", 1000)
    row = app.state.db.one("SELECT credentials_enc FROM broker_accounts WHERE id=?", (acc["id"],))
    assert "starting_balance" not in (row["credentials_enc"] or "")  # Fernet ciphertext


def test_sync_paper_account(client, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "Paper", 2500)
    resp = client.post(f"/accounts/{acc['id']}/sync", headers=hdrs)
    assert resp.status_code == 200
    assert resp.json()["balance"] == 2500


def test_delete_account(client, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs)
    assert client.delete(f"/accounts/{acc['id']}", headers=hdrs).status_code == 200
    assert client.get("/accounts", headers=hdrs).json()["accounts"] == []


def test_delete_referenced_account_blocked(client, auth):
    hdrs, _ = auth
    m = bind_paper(client, hdrs, "M")
    f = bind_paper(client, hdrs, "F")
    from conftest import make_copier
    make_copier(client, hdrs, m["id"], [f["id"]])
    resp = client.delete(f"/accounts/{f['id']}", headers=hdrs)
    assert resp.status_code == 400
    assert "referenced by a copier" in resp.json()["detail"]


def test_row_level_isolation(client, auth, auth2):
    """User A never sees user B's accounts (404, not 403)."""
    acc = bind_paper(client, auth[0], "A's account")
    assert client.get(f"/accounts/{acc['id']}", headers=auth2[0]).status_code == 404
    assert client.get(f"/accounts/{acc['id']}", headers=auth[0]).status_code == 200
    assert client.get("/accounts", headers=auth2[0]).json()["accounts"] == []
