"""The rails added in this pass: attached protections, kill-switch scope,
flatten, and the live-authorization decay.

Each one exists because the previous behaviour was quietly wrong in a way the
plan forbids:

* `sl`/`tp` on a ticket were **accepted and dropped** — the order filled
  unprotected while the panel showed a stop. §45.2 says the ticket disables a
  protection the venue cannot honor and says why; paper cannot honor attached
  protections, so the ticket now refuses with a reason rather than lying.
* `GET /api/kill` returned every user's switches. That is a cross-tenant leak
  of strategy: "account 41 stopped out after NFP" is information.
* `flatten` closed positions but left the working orders that would re-open
  them.
* A `live_permitted=True` granted years ago outlived its ceremony.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.identity import User
from app.models.trading import Account, KillSwitch, Venue


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def venue(db):
    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
              paper_default=True)
    db.add(v)
    db.commit()
    return v


@pytest.fixture()
def auth(client, user):
    token = client.post("/api/auth/login", json={
        "email": user.email, "password": "password123"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def _account(db, user, venue, label="rails", **overrides):
    fields = {"environment": "paper", "balance": 10_000, "equity": 10_000,
              "api_enabled": True, "copying_allowed": True}
    fields.update(overrides)
    a = Account(user_id=user.id, venue_id=venue.id, label=label, **fields)
    db.add(a)
    db.commit()
    return a


def _other_user(db, email="other@example.com"):
    from app.core.security import hash_password

    u = User(email=email, hashed_password=hash_password("password123"),
             display_name="Other")
    db.add(u)
    db.commit()
    return u


def _order(client, auth, account_id, **overrides):
    body = {"instrument": "EURUSD", "side": "buy", "type": "market", "quantity": 1.0}
    body.update(overrides)
    return client.post(f"/api/accounts/{account_id}/orders", headers=auth, json=body)


# -- attached protections (§45.2, §48.10) ---------------------------------------

def test_a_stop_loss_is_refused_when_the_venue_cannot_attach_one(client, auth, db,
                                                                 user, venue, hot):
    account = _account(db, user, venue)
    resp = _order(client, auth, account.id, sl=1.0700)
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["rail"] == "capability"
    assert "sl" in detail["fields"]
    # the remedy names the workaround that *does* exist on this venue
    assert "separate" in detail["remedy"].lower()
    # and nothing reached the record
    assert client.get(f"/api/accounts/{account.id}/orders",
                      headers=auth).json() == []


def test_take_profit_and_trailing_are_refused_the_same_way(client, auth, db, user,
                                                           venue, hot):
    account = _account(db, user, venue)
    for body in ({"tp": 1.0900}, {"trailing": 20}):
        resp = _order(client, auth, account.id, **body)
        assert resp.status_code == 422, resp.text
        assert resp.json()["detail"]["rail"] == "capability"


def test_a_plain_entry_still_works(client, auth, db, user, venue, hot):
    from app.data import make_tick

    hot.push_tick("EURUSD", make_tick("EURUSD", 1_700_000_000_000,
                                      bid=1.08425, ask=1.08435).to_dict())
    account = _account(db, user, venue)
    resp = _order(client, auth, account.id)
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "filled"


# -- the kill switch's scope (§24.1) --------------------------------------------

def test_kill_state_is_scoped_to_the_caller(client, auth, db, user, venue):
    mine = _account(db, user, venue, label="mine")
    other = _other_user(db)
    theirs = _account(db, other, venue, label="theirs")

    created = client.post("/api/kill", headers=auth, json={
        "level": "account", "scope_id": mine.id, "stop_intents": True,
        "reason": "mine"})
    assert created.status_code == 201, created.text
    db.add(KillSwitch(level="account", scope_id=theirs.id, stop_intents=True,
                      reason="theirs"))
    db.commit()

    state = client.get("/api/kill", headers=auth).json()["switches"]
    scopes = [(row["level"], row["scope_id"]) for row in state]
    assert ("account", mine.id) in scopes
    assert ("account", theirs.id) not in scopes        # not my business


def test_a_user_cannot_kill_another_users_account(client, auth, db, user, venue):
    other = _other_user(db)
    theirs = _account(db, other, venue, label="theirs")
    resp = client.post("/api/kill", headers=auth, json={
        "level": "account", "scope_id": theirs.id, "reason": "not mine"})
    assert resp.status_code == 404


def test_only_an_operator_halts_the_platform(client, auth, db, user, venue):
    resp = client.post("/api/kill", headers=auth, json={
        "level": "platform", "stop_intents": True, "reason": "flash crash"})
    assert resp.status_code == 403
    assert resp.json()["detail"]["rail"] == "authorization"


def test_an_operator_can(client, auth, db, user, venue):
    user.is_operator = True
    db.commit()
    resp = client.post("/api/kill", headers=auth, json={
        "level": "platform", "stop_intents": True, "reason": "flash crash"})
    assert resp.status_code == 201
    switches = client.get("/api/kill", headers=auth).json()["switches"]
    platform = next(s for s in switches if s["level"] == "platform")
    assert platform["stop_intents"] is True


# -- flatten (§24.1) ------------------------------------------------------------

def test_flatten_cancels_the_working_orders_too(client, auth, db, user, venue, hot):
    """Closing the position but leaving a resting buy is not "flat" — the next
    tick re-opens the trade the user just closed."""
    from app.data import make_tick

    hot.push_tick("EURUSD", make_tick("EURUSD", 1_700_000_000_000,
                                      bid=1.08995, ask=1.09005).to_dict())
    account = _account(db, user, venue)

    entry = _order(client, auth, account.id)
    assert entry.status_code == 201
    resting = _order(client, auth, account.id, type="limit", limit_price=1.0800)
    assert resting.status_code == 201, resting.text

    resp = client.post("/api/kill", headers=auth, json={
        "level": "account", "scope_id": account.id, "flatten": True,
        "reason": "flatten now"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["positions_flattened"] >= 1
    assert body["orders_cancelled"] >= 1

    # nothing is left working, so nothing can re-open the position
    orders = client.get(f"/api/accounts/{account.id}/orders", headers=auth).json()
    assert all(o["status"] not in ("working", "dispatched") for o in orders)


def test_flatten_refuses_another_users_account(client, auth, db, user, venue):
    other = _other_user(db)
    theirs = _account(db, other, venue)
    resp = client.post("/api/kill", headers=auth, json={
        "level": "account", "scope_id": theirs.id, "flatten": True,
        "reason": "not mine"})
    assert resp.status_code == 404


# -- the live-authorization decay (§23.3) ---------------------------------------

def test_a_stale_live_authorization_is_revoked_on_read(client, auth, db, user, venue):
    from datetime import datetime, timedelta, timezone

    from app.models.hardening import CeremonyRecord

    account = _account(db, user, venue, label="live", environment="live",
                       live_permitted=True)
    db.add(CeremonyRecord(account_id=account.id, user_id=user.id,
                          checklist={"phrase_ok": True}, passed=True,
                          ts=datetime.now(timezone.utc) - timedelta(days=400)))
    db.commit()

    body = client.get(f"/api/accounts/{account.id}", headers=auth).json()
    assert body["live_permitted"] is False
    db.expire_all()
    assert db.get(Account, account.id).live_permitted is False


def test_a_fresh_live_authorization_stands(client, auth, db, user, venue):
    from app.models.hardening import CeremonyRecord

    account = _account(db, user, venue, label="live", environment="live",
                       live_permitted=True)
    db.add(CeremonyRecord(account_id=account.id, user_id=user.id,
                          checklist={"phrase_ok": True}, passed=True))
    db.commit()
    body = client.get(f"/api/accounts/{account.id}", headers=auth).json()
    assert body["live_permitted"] is True
