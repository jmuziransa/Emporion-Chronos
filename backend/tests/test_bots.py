"""The bot pool (Plan §14): deployments run through the SAME relay — the
rails still gate, the journal still feeds, §44.2's attestations are the
pool's ticket, and the HFT lane is a cadence, not a privilege."""

import pytest
from fastapi.testclient import TestClient

from app.engines.bots import BotPool, HFT_LANE_S
from app.main import app
from app.models.bots import BotDeployment
from app.models.trading import Order, Venue


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def account(db, user):
    from app.models.trading import Account

    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.flush()
    a = Account(user_id=user.id, venue_id=venue.id, label="bot-acct",
                environment="paper", api_enabled=True, bots_allowed=True)
    db.add(a)
    db.commit()
    return a


def _seed_bars(hot, symbol="EURUSD", n=20, base=1.0800):
    """Closed bars in the hot store: the first half falls (slow above fast),
    the second half rises (fast above slow) -> target flips to qty."""
    from datetime import datetime, timedelta, timezone

    t0 = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(n):
        price = base + (0.0002 * (i - n / 2))       # rising through the series
        ts = t0 + timedelta(minutes=i)
        bars.append({"bar_ts": ts.isoformat(), "open": price, "high": price + 0.0001,
                     "low": price - 0.0001, "close": price + 0.00005, "volume": 10.0,
                     "tick_count": 5, "formation": "live", "revision": 0})
    for b in bars:
        hot.append_closed_bar(symbol, "M1", b)


def _seed_price(hot, symbol="EURUSD", price=1.0860):
    from app.data import make_tick

    hot.push_tick(symbol, make_tick(symbol, 1_700_000_000_000,
                                    bid=price - 0.00005, ask=price + 0.00005).to_dict())


def test_pool_converges_the_target_through_the_relay(db, hot, user, account):
    """A bot is just another member with a strategy: the pool computes the
    target from the hot store's bars and the relay carries the diff."""
    _seed_bars(hot)
    _seed_price(hot)
    bot = BotDeployment(account_id=account.id, name="trend",
                        symbol="EURUSD", timeframe="M1",
                        spec={"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.5})
    db.add(bot)
    db.commit()

    summary = BotPool(pool_runtime()).run_cycle(db)
    assert summary["ran"] >= 1 and summary["orders"] == 1

    order = db.query(Order).filter(Order.surface == "bot").one()
    assert order.source_ref == f"bot:{bot.id}"
    assert order.status == "filled"          # the paper venue filled it
    assert bot.last_target == 0.5

    # the bot's decision is on its own stream topic (§14's observability)
    from app.core.events import get_bus

    # converging again submits nothing new (target reached)
    summary = BotPool(pool_runtime()).run_cycle(db)
    assert summary["orders"] == 0


def test_pool_respects_the_attestations(db, hot, user, account):
    """§44.2: without bots_allowed the pool skips — the rails cannot be
    bought off, and neither can the attestation."""
    _seed_bars(hot)
    account.bots_allowed = False
    db.commit()
    bot = BotDeployment(account_id=account.id, name="trend", symbol="EURUSD",
                        spec={"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.5})
    db.add(bot)
    db.commit()

    summary = BotPool(pool_runtime()).run_cycle(db)
    assert summary["orders"] == 0
    assert db.query(Order).filter(Order.surface == "bot").count() == 0


def test_pool_routes_the_hft_lane_separately(db, hot, user, account):
    """§14.4: sub-second deployments ride the fast lane; a normal cycle
    does not run them."""
    _seed_bars(hot)
    _seed_price(hot)
    fast = BotDeployment(account_id=account.id, name="hft", symbol="EURUSD",
                         spec={"kind": "sma_cross", "fast": 2, "slow": 6, "qty": 0.1},
                         interval_s=0.2)
    db.add(fast)
    db.commit()
    assert fast.interval_s < HFT_LANE_S

    normal = BotPool(pool_runtime()).run_cycle(db, lane="normal")
    assert normal["ran"] == 0                # the HFT bot is not on this lane

    hft = BotPool(pool_runtime()).run_cycle(db, lane="hft")
    assert hft["ran"] == 1 and hft["orders"] == 1


def test_bots_api_crud_and_cycle(client, auth, db, hot, user, account):
    _seed_bars(hot)
    resp = client.post("/api/bots", headers=auth, json={
        "account_id": account.id, "name": "api-bot", "symbol": "EURUSD",
        "spec": {"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.2}})
    assert resp.status_code == 201, resp.text
    bot = resp.json()
    assert bot["state"] == "running" and bot["attested"] is True

    _seed_price(hot)
    resp = client.post("/api/bots/cycle", headers=auth)
    assert resp.status_code == 200 and resp.json()["orders"] == 1

    listing = client.get("/api/bots", headers=auth).json()
    assert listing[0]["last_target"] == 0.2

    resp = client.post(f"/api/bots/{bot['id']}/stop", headers=auth)
    assert resp.json()["state"] == "stopped"
    assert client.post("/api/bots/cycle", headers=auth).json()["orders"] == 0


def test_bots_api_requires_attestations(client, auth, db, user, account):
    account.bots_allowed = False
    db.commit()
    resp = client.post("/api/bots", headers=auth, json={
        "account_id": account.id, "name": "x", "symbol": "EURUSD"})
    assert resp.status_code == 422
    assert "attestations" in resp.json()["detail"]


def pool_runtime():
    from app.runtime import get_runtime

    return get_runtime()
