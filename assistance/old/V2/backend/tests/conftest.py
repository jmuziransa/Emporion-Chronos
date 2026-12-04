"""Shared fixtures: fresh DB per test, TestClient, auth helpers."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.brokers.paper import PaperBroker  # noqa: E402
from app.database import Database  # noqa: E402
from app.engines.copying import CopyEngine  # noqa: E402
from app.events import EventBus  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    yield database
    database.close()


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.settings.seed_demo", False)
    # fresh paper broker per test (singleton) BEFORE the app builds its registry
    PaperBroker._instance = None
    application = create_app(db_path=str(tmp_path / "api.db"), start_engine=False, seed=False)
    yield application


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client):
    """Register a user, return (headers, user)."""
    resp = client.post("/auth/register", json={
        "email": "trader@example.com", "password": "supersecret1"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


@pytest.fixture()
def auth2(client):
    """Second isolated user (row-level isolation tests)."""
    resp = client.post("/auth/register", json={
        "email": "other@example.com", "password": "supersecret1"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


@pytest.fixture()
def admin(client):
    """Admin user (first registered user becomes admin)."""
    resp = client.post("/auth/register", json={
        "email": "admin@example.com", "password": "supersecret1"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["user"]["role"] == "admin"
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


def bind_paper(client, headers, label="Paper Account", balance=10_000):
    resp = client.post("/accounts", headers=headers, json={
        "platform": "paper", "label": label,
        "credentials": {"starting_balance": balance}})
    assert resp.status_code == 201, resp.text
    return resp.json()["account"]


def make_copier(client, headers, master_id, follower_ids, **overrides):
    body = {
        "name": "Test Copier",
        "master_account_id": master_id,
        "risk_type": "lot_multiplier",
        "risk_params": {"multiplier": 1.0},
        "followers": [{"account_id": fid} for fid in follower_ids],
        "start_active": True,
    }
    body.update(overrides)
    resp = client.post("/copiers", headers=headers, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["copier"]


@pytest.fixture()
def auth3(client):
    """Third isolated user (sharing tests)."""
    resp = client.post("/auth/register", json={
        "email": "third@example.com", "password": "supersecret1"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]
