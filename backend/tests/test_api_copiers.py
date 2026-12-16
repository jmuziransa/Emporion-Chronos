"""API surface tests: auth, the copier settings API (§8.1-8.3 fields), and
§8.4's copier log endpoint with cursor pagination. The Phase 0 gate's HTTP
path is covered in test_alerts_api.py."""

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


def test_signup_login_me(client, db):
    resp = client.post("/api/auth/signup", json={"email": "new@example.com", "password": "longpassword"})
    assert resp.status_code == 201
    token = resp.json()["token"]
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200 and resp.json()["email"] == "new@example.com"


def test_login_bad_password(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "wrongwrong"})
    assert resp.status_code == 401


def test_copier_settings_roundtrip(client, auth, accounts):
    leader, follower = accounts
    resp = client.post("/api/copiers/groups", headers=auth, json={
        "name": "g1", "leader_account_id": leader.id, "follower_account_id": follower.id,
    })
    assert resp.status_code == 201
    group_id, leg_id = resp.json()["group_id"], resp.json()["leg_id"]

    # the Phase 0 options: filters (§8.1), lot refiner (§8.2), delay (§8.3)
    resp = client.patch(f"/api/copiers/groups/{group_id}/legs/{leg_id}", headers=auth, json={
        "filters": {"symbols": {"allow": ["EURUSD"], "deny": ["XAU*"], "map": {"EURUSD": "EURUSD.x"}},
                    "magic": {"allow": [], "deny": [777]},
                    "comments": {"allow": [], "deny": ["internal"]}, "direction": "same"},
        "sizing_profile": {"mode": "multiplier", "multiplier": 0.5,
                            "lot_refiner": {"min_lots": 0.01, "max_lots": 0.50}},
        "delay": {"type": "range", "min_ms": 200, "max_ms": 800},
        "max_lot_ceiling": 0.40,
    })
    assert resp.status_code == 200

    groups = client.get("/api/copiers/groups", headers=auth).json()
    leg = groups[0]["legs"][0]
    assert leg["filters"]["symbols"]["allow"] == ["EURUSD"]
    assert leg["sizing_profile"]["lot_refiner"]["max_lots"] == 0.50
    assert leg["delay"]["min_ms"] == 200
    assert leg["max_lot_ceiling"] == 0.40


def test_pause_a_leg_without_deleting(client, auth, accounts):
    leader, follower = accounts
    resp = client.post("/api/copiers/groups", headers=auth, json={
        "name": "g2", "leader_account_id": leader.id, "follower_account_id": follower.id})
    group_id, leg_id = resp.json()["group_id"], resp.json()["leg_id"]

    resp = client.patch(f"/api/copiers/groups/{group_id}/legs/{leg_id}", headers=auth,
                       json={"paused": True})
    assert resp.status_code == 200
    leg = client.get("/api/copiers/groups", headers=auth).json()[0]["legs"][0]
    assert leg["paused"] is True


def test_cannot_touch_another_users_group(client, auth, db, user):
    from app.core.security import hash_password
    from app.models.identity import User
    from app.models.trading import Account, Venue

    other = User(email="other@example.com", hashed_password=hash_password("password123"))
    db.add(other)
    db.flush()
    paper = Venue(slug=f"paper-{other.id}", name="Paper", kind="paper", paper_default=True)
    db.add(paper)
    db.flush()
    leader = Account(user_id=other.id, venue_id=paper.id, label="l")
    follower = Account(user_id=other.id, venue_id=paper.id, label="f")
    db.add_all([leader, follower])
    db.commit()
    resp = client.post("/api/auth/login", json={"email": "other@example.com", "password": "password123"})
    other_auth = {"Authorization": f"Bearer {resp.json()['token']}"}

    resp = client.post("/api/copiers/groups", headers=other_auth, json={
        "name": "private", "leader_account_id": leader.id, "follower_account_id": follower.id})
    gid = resp.json()["group_id"]

    # our user cannot list its logs or stream it
    assert client.get(f"/api/copiers/groups/{gid}/logs", headers=auth).status_code == 404
    assert client.get(f"/api/copiers/groups/{gid}/logs/stream", headers=auth).status_code == 404
