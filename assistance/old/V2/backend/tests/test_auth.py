"""Auth tests: register / login / refresh / me / RBAC / API keys."""
import pytest
from conftest import bind_paper


def test_register_login_me(client):
    resp = client.post("/auth/register", json={
        "email": "a@b.com", "password": "supersecret1"})
    assert resp.status_code == 201
    tokens = resp.json()
    assert tokens["access_token"] and tokens["refresh_token"]
    assert tokens["user"]["email"] == "a@b.com"
    assert tokens["user"]["role"] == "admin"  # first user is admin

    resp = client.post("/auth/login", json={"email": "a@b.com", "password": "supersecret1"})
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "a@b.com"

    hdrs = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = client.get("/auth/me", headers=hdrs)
    assert me.status_code == 200
    assert me.json()["email"] == "a@b.com"


def test_duplicate_email_409(client):
    client.post("/auth/register", json={"email": "a@b.com", "password": "supersecret1"})
    resp = client.post("/auth/register", json={"email": "a@b.com", "password": "another1234"})
    assert resp.status_code == 409


def test_wrong_password_401(client):
    client.post("/auth/register", json={"email": "a@b.com", "password": "supersecret1"})
    resp = client.post("/auth/login", json={"email": "a@b.com", "password": "wrongpass1"})
    assert resp.status_code == 401


def test_register_validation_short_password(client):
    resp = client.post("/auth/register", json={"email": "a@b.com", "password": "short"})
    assert resp.status_code == 422


def test_refresh_rotation(client):
    tokens = client.post("/auth/register", json={
        "email": "a@b.com", "password": "supersecret1"}).json()
    resp = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200
    new = resp.json()
    assert new["access_token"]
    # old refresh token is revoked after rotation
    resp2 = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp2.status_code == 401


def test_me_requires_auth(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer bogus"}).status_code == 401


def test_rbac_admin_endpoints(client):
    """Non-admin user gets 403 on admin endpoints; admin passes."""
    # first registered user becomes admin
    r_admin = client.post("/auth/register", json={"email": "root@x.com", "password": "supersecret1"})
    admin_h = {"Authorization": f"Bearer {r_admin.json()['access_token']}"}
    assert client.get("/admin/users", headers=admin_h).status_code == 200

    # second user is a plain 'user' -> 403 on admin endpoints
    r_user = client.post("/auth/register", json={"email": "plain@x.com", "password": "supersecret1"})
    user_h = {"Authorization": f"Bearer {r_user.json()['access_token']}"}
    assert client.get("/admin/users", headers=user_h).status_code == 403
    assert client.get("/admin/stats", headers=user_h).status_code == 403


def test_first_user_admin_second_user(client):
    client.post("/auth/register", json={"email": "first@x.com", "password": "supersecret1"})
    r2 = client.post("/auth/register", json={"email": "second@x.com", "password": "supersecret1"})
    assert r2.json()["user"]["role"] == "user"


def test_api_key_flow(client):
    """Admin creates an API key; it authenticates the ops tier."""
    r = client.post("/auth/register", json={"email": "adm@x.com", "password": "supersecret1"})
    admin_h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    key_resp = client.post("/auth/api-keys", headers=admin_h, json={"label": "ops"})
    assert key_resp.status_code == 201
    key = key_resp.json()["key"]

    me = client.get("/auth/me", headers={"X-API-Key": key})
    assert me.status_code == 200
    # unknown key rejected
    assert client.get("/auth/me", headers={"X-API-Key": "ec_bogus.deadbeef"}).status_code == 401


def test_ws_ticket_flow(client, auth):
    hdrs, user = auth
    t = client.post("/auth/ws-ticket", headers=hdrs).json()
    assert t["ticket"]
    # ticket works on the WS (and is one-time)
    with client.websocket_connect(f"/events/ws?ticket={t['ticket']}") as ws:
        pass
    # reused ticket must fail -> server closes with 4401; TestClient raises on connect
    with pytest.raises(Exception):
        with client.websocket_connect(f"/events/ws?ticket={t['ticket']}") as ws:
            pass


def test_ws_requires_auth(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/events/ws") as ws:
            pass
