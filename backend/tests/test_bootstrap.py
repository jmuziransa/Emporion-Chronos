"""First-run bootstrap (§9.1, §45.2): a fresh deployment has the paper venue,
the core instruments, the market calendar and (optionally) a demo user before
anyone has clicked anything.

The gap this covers: `docker compose up` on an empty database produced an app
that rendered a signup form, then an empty ticket — no venues to connect to,
no instruments to trade, no calendar for the news rail. The bootstrap is
idempotent, because every restart runs it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.bootstrap import (
    CORE_INSTRUMENTS,
    ensure_core_records,
    ensure_demo_user,
    ensure_instruments,
    ensure_venues,
)
from app.main import app
from app.models.market import Instrument
from app.models.trading import Venue


def test_bootstrap_creates_the_paper_venue_once(db):
    venues = ensure_venues(db)
    db.commit()
    assert "paper" in [v.slug for v in venues]
    assert db.query(Venue).filter(Venue.slug == "paper").count() == 1
    assert db.query(Venue).filter(Venue.paper_default.is_(True)).count() == 1

    # idempotent: every boot runs this, and it reports only what it created
    assert ensure_venues(db) == []
    db.commit()
    assert db.query(Venue).count() == len(venues)


def test_bootstrap_registers_the_core_instruments(db):
    ensure_venues(db)
    db.commit()
    created = ensure_instruments(db)
    db.commit()
    symbols = {i.symbol for i in db.query(Instrument).all()}
    assert {spec["symbol"] for spec in CORE_INSTRUMENTS} <= symbols
    assert len(created) == len(CORE_INSTRUMENTS)

    again = ensure_instruments(db)
    db.commit()
    assert again == []                    # nothing duplicated on the second pass
    assert db.query(Instrument).count() == len(CORE_INSTRUMENTS)


def test_bootstrap_demo_user_is_opt_in(db):
    user = ensure_demo_user(db)
    db.commit()
    assert user is not None
    assert user.email == "demo@emporion.local"
    # the demo user owns neither live permissions nor the operator flag
    assert user.is_operator is False

    # a second call returns the same row rather than a duplicate
    assert ensure_demo_user(db).id == user.id
    db.commit()


def test_ensure_core_records_is_safe_twice(db):
    first = ensure_core_records(db)
    second = ensure_core_records(db)
    assert first["venues"] > 0 and first["instruments"] > 0
    assert second["venues"] == 0 and second["instruments"] == 0


def test_a_fresh_install_can_trade_immediately(db):
    """The whole point: bootstrap, sign up, place an order — no fixtures."""
    ensure_core_records(db)
    db.commit()
    with TestClient(app) as client:
        signup = client.post("/api/auth/signup", json={
            "email": "first@example.com", "password": "a-long-password-1"})
        assert signup.status_code == 201, signup.text
        token = signup.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        venues = client.get("/api/venues", headers=headers).json()
        slugs = [v["slug"] for v in venues]
        assert "paper" in slugs
        paper = next(v for v in venues if v["slug"] == "paper")
        assert paper["paper_default"] is True

        instruments = client.get("/api/market/instruments", headers=headers).json()
        assert any(i["symbol"] == "EURUSD" for i in instruments)

        account = client.post("/api/accounts", headers=headers,
                              json={"label": "first", "venue": "paper"}).json()
        client.patch(f"/api/accounts/{account['id']}", headers=headers,
                     json={"attestations": {"api_enabled": True}})
        order = client.post(f"/api/accounts/{account['id']}/orders", headers=headers,
                            json={"instrument": "EURUSD", "side": "buy",
                                  "type": "market", "quantity": 0.1})
        assert order.status_code == 201, order.text


def test_the_first_user_becomes_the_operator(db, monkeypatch):
    """§23.5: somebody has to be able to verify the audit chain on a fresh
    install. Exactly one user — the first — gets the flag, and it is a
    deployment switch, not an accident."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_first_user_operator", True)
    with TestClient(app) as client:
        first = client.post("/api/auth/signup", json={
            "email": "ops@example.com", "password": "a-long-password-1"}).json()
        second = client.post("/api/auth/signup", json={
            "email": "two@example.com", "password": "a-long-password-1"}).json()

    assert first["is_operator"] is True
    assert second["is_operator"] is False


def test_operator_flag_is_not_granted_when_the_switch_is_off(db, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_first_user_operator", False)
    with TestClient(app) as client:
        first = client.post("/api/auth/signup", json={
            "email": "ops@example.com", "password": "a-long-password-1"}).json()
    assert first["is_operator"] is False
    # ... and the operator surface stays closed to them
    with TestClient(app) as client:
        resp = client.get("/api/audit/verify",
                          headers={"Authorization": f"Bearer {first['token']}"})
    assert resp.status_code == 403


@pytest.fixture(autouse=True)
def _allow_bootstrap_here(monkeypatch):
    """This module is about the bootstrap: let the lifespan run it, and keep
    the demo user off (a user row would make 'first user' ambiguous)."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "bootstrap_core_records", True)
    monkeypatch.setattr(settings, "bootstrap_demo_user", False)
