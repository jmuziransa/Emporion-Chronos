"""Test harness (decision B3): fresh SQLite schema per test, fakeredis hot
store, isolated event bus. Production compose pins Postgres + Redis.

The env is set at module import — BEFORE any `app.*` import creates the
engine — so the suite never touches a real store."""

from __future__ import annotations

import os
import tempfile

os.environ.setdefault("EMPORION_SECRET_KEY", "test-secret-must-be-32-bytes-long-xx")
os.environ.setdefault("EMPORION_REDIS_URL", "")
os.environ.setdefault("EMPORION_VAULT_KEY",
                             "uZEvJHGWbM6VnPB6Z2RscT9_LjKVC5mMCJbEpFq3sW4=")
# the suite owns its own fixtures: the app-level bootstrap would insert the
# venues each test already creates (and the paper venue is the one every
# fixture needs to control). `tests/test_bootstrap.py` exercises it directly.
os.environ.setdefault("EMPORION_BOOTSTRAP_CORE_RECORDS", "false")
# the ceremony's 24-hour cooling delay is real behaviour, tested with the
# delay configured to zero (the flow is identical; only the clock differs)
os.environ.setdefault("EMPORION_LIVE_CEREMONY_COOLING_S", "0")

_TMP_DB = tempfile.mkdtemp(prefix="emporion-test-")
os.environ["EMPORION_DATABASE_URL"] = f"sqlite:///{_TMP_DB}/test.db"

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_bus():
    """A fresh bus, alert engine, adapter runtime, and hot store per test
    keeps SSE/subscriber state, escalation timers, the per-account adapter
    cache (whose simulated paper positions are per-account state), and the
    forming-bar/ring state (which would otherwise leak bars between tests)
    isolated."""
    from app.core import events, hotstore, vault as vault_mod
    from app.bridge import hub as bridge_hub
    from app.engines.alerts import engine as alerts_engine
    from app import runtime

    from app.core import ratelimit as ratelimit_mod

    events._BUS = events.EventBus()
    ratelimit_mod.reset_auth_limiter()
    alerts_engine._ENGINE = alerts_engine.AlertEngine()
    # the hot store resets first (dropping the cached client — HotStore()
    # alone would wrap the same fakeredis and leak rings across tests);
    # the runtime captures get_hotstore() at construction, so it must be
    # rebuilt after the store it will hold; the bridge hub holds terminal
    # sockets, which never survive a test boundary
    hotstore._REDIS = None
    hotstore._HOT = hotstore.HotStore()
    bridge_hub.reset_bridge_hub()
    vault_mod.reset_vault()
    runtime._RUNTIME = runtime.Runtime()
    yield


@pytest.fixture(autouse=True)
def _clean_schema():
    """Drop and recreate every table per test: total isolation, no ordering."""
    from app.core.db import Base, engine, init_db

    init_db()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    from app.core.db import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def hot():
    from app.core.hotstore import get_hotstore

    return get_hotstore()


@pytest.fixture()
def user(db):
    from app.core.security import hash_password
    from app.models.identity import User

    u = User(email="trader@example.com", hashed_password=hash_password("password123"),
             display_name="Test Trader")
    db.add(u)
    db.commit()
    return u


@pytest.fixture()
def accounts(db, user):
    """A paper leader account and a paper follower account — the paper-
    everywhere rule (§54.2) means every test rides the default venue."""
    from app.models.trading import Account, Venue

    paper = Venue(slug="paper", name="Paper", kind="paper", auth_model="none", paper_default=True)
    db.add(paper)
    db.flush()
    leader = Account(user_id=user.id, venue_id=paper.id, label="leader", environment="paper",
                     balance=50_000, equity=50_000, copying_allowed=True)
    follower = Account(user_id=user.id, venue_id=paper.id, label="follower", environment="paper",
                       balance=20_000, equity=20_000, copying_allowed=True)
    db.add_all([leader, follower])
    db.commit()
    return leader, follower


@pytest.fixture()
def group(db, user, accounts):
    from app.models.copying import CopyGroup, CopyLeg

    leader, follower = accounts
    g = CopyGroup(owner_id=user.id, name="test group", leader_account_id=leader.id)
    db.add(g)
    db.flush()
    leg = CopyLeg(group_id=g.id, follower_account_id=follower.id, label="leg-1")
    db.add(leg)
    db.commit()
    g.legs.append(leg)
    return g


LEADER_TRADE = {
    "trade_id": "t-1",
    "symbol": "EURUSD",
    "side": "buy",
    "volume": 80_000.0,           # 0.80 lots on a 100k contract (§46.4)
    "leader_equity": 50_000.0,
    "follower_equity": 20_000.0,
    "volume_step": 0.01,
}
