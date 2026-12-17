"""Phase 4 — closing the honest limits: the strategy lab API (§52, §36.2)
over real bars, the production HTTP transports (D31) with their failure
taxonomy, and §21's Redis pub/sub bus bridge."""

import json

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
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def market(db, user, hot):
    """A registered EURUSD with 100+ closed M1 bars in the hot store — a
    series long enough to walk-forward."""
    import tempfile
    from datetime import datetime, timedelta, timezone

    from app.data import IngestionPipeline, bar_start_ms
    from app.data.registry import InstrumentRegistry
    from app.models.trading import Venue

    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.flush()
    row, err = InstrumentRegistry(db).propose(
        venue.id, "EURUSD", symbol="EURUSD", kind="forex",
        units_per_lot=100_000.0, lot_step=0.01)
    assert err is None
    db.commit()

    pipe = IngestionPipeline(db, hot, archive_root=tempfile.mkdtemp() + "/pq")
    pipe.register_instrument(row)

    # a rising-then-falling series so an SMA cross actually trades
    t0 = bar_start_ms(1_700_000_000_000, 60_000)
    for i in range(120):
        price = 1.0800 + 0.0004 * i - 0.00008 * (i - 60) ** 2 / 8
        pipe.ingest_raw("EURUSD", t0 + i * 61_000,
                        bid=price - 0.00005, ask=price + 0.00005,
                        volume=5.0, connection_id="paper-1")
    return row


# -- the strategy lab API ----------------------------------------------------------

def test_backtest_over_real_bars(client, auth, market):
    resp = client.post("/api/strategies/backtest", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M1",
        "spec": {"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.1}})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["truth_label"] == "simulated"          # §55.6 over the wire
    assert body["source"] == "hot" and body["bars"] >= 100
    assert len(body["content_hash"]) == 64             # the golden hash
    stats = body["stats"]
    assert {"total_return_pct", "max_drawdown_pct", "trades", "win_rate_pct",
            "costs_paid"} <= set(stats)
    assert stats["costs_paid"] > 0                     # every cost paid
    assert body["trades"] and body["trades"][0]["mae"] >= 0.0

    # deterministic: the same request hashes identically (§52.10)
    again = client.post("/api/strategies/backtest", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M1",
        "spec": {"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.1}}).json()
    assert again["content_hash"] == body["content_hash"]


def test_backtest_is_honest_about_coverage(client, auth, market, hot):
    # a symbol with no bars: 404/422, never a fabricated series
    from app.data import make_tick

    hot.push_tick("NOPE", make_tick("NOPE", 1, bid=1.0, ask=1.1).to_dict())
    resp = client.post("/api/strategies/backtest", headers=auth, json={
        "symbol": "NOPE", "timeframe": "M1",
        "spec": {"kind": "sma_cross"}})
    assert resp.status_code in (404, 422)
    # unknown timeframe and unknown kinds reject
    resp = client.post("/api/strategies/backtest", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M3"})
    assert resp.status_code == 422
    resp = client.post("/api/strategies/backtest", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M1",
        "spec": {"kind": "nonsense"}})
    assert resp.status_code == 422


def test_optimizer_reports_fragility_over_the_wire(client, auth, market):
    resp = client.post("/api/strategies/optimize", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M1",
        "grid": {"fast": [2, 3, 4], "slow": [6, 8, 10]}})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["best_params"]["fast"] in (2, 3, 4)
    assert set(body["fragility"]) == {"fast", "slow"}
    assert isinstance(body["fragile"], bool)
    assert body["scores"][0]["score"] == body["best_score"]  # best-first


def test_walk_forward_folds_are_engine_cut(client, auth, market):
    resp = client.post("/api/strategies/walk-forward", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M1",
        "grid": {"fast": [2, 3], "slow": [6, 8]}})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["folds"] >= 1
    assert body["truth_label"] == "simulated"
    # every fold runs on the same OOS-only slice length (the last bar in
    # the ring never closes, so the engine sees one fewer than ingested —
    # the test follows the engine, not an assumption)
    fold_sizes = {f["bars"] for f in body["per_fold"]}
    assert len(fold_sizes) == 1 and fold_sizes.pop() >= 5
    assert "mean_return_pct" in body["aggregate"]


def test_monte_carlo_percentiles_over_the_wire(client, auth, market):
    resp = client.post("/api/strategies/monte-carlo", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "M1",
        "spec": {"kind": "sma_cross", "fast": 3, "slow": 8}, "runs": 300})
    assert resp.status_code == 200
    body = resp.json()
    assert body["runs"] == 300
    assert body["terminal_p5"] <= body["terminal_p50"] <= body["terminal_p95"]


# -- D31: the production HTTP transports ---------------------------------------------

class _MockResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {"status": "FILLED",
                                                             "ticket": 1}

    def json(self):
        return self._payload


def _mock_transport(handler):
    import httpx

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_http_transport_dispatches_and_normalizes():
    import httpx

    from app.venues.transports import HttpTransport

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"status": "FILLED", "ticket": 9})

    transport = HttpTransport("https://api.example.com",
                              headers={"Authorization": "Bearer tok"},
                              client=_mock_transport(handler))
    response = transport.call("POST /api/v2/trade/order", {"symbol": "EURUSD"})
    assert seen["method"] == "POST" and seen["path"] == "/api/v2/trade/order"
    assert seen["auth"] == "Bearer tok" and seen["body"]["symbol"] == "EURUSD"
    assert response["ticket"] == 9


def test_http_transport_failure_taxonomy():
    """§45.15: a timeout is rate-limited (a slow venue IS load), an
    unreachable venue is market-closed, a 5xx is rate-limited."""
    import httpx

    from app.venues.transports import HttpTransport, TransportError

    def timeout_handler(request):
        raise httpx.ReadTimeout("venue slow")

    def refuse_handler(request):
        raise httpx.ConnectError("connection refused")

    def five_hundred(request):
        return httpx.Response(503, json={"error": "overloaded"})

    transport = HttpTransport("https://x", client=_mock_transport(timeout_handler))
    with pytest.raises(TransportError) as exc:
        transport.call("POST /trade", {})
    assert exc.value.normalized == "rate-limited"

    transport = HttpTransport("https://x", client=_mock_transport(refuse_handler))
    with pytest.raises(TransportError) as exc:
        transport.call("POST /trade", {})
    assert exc.value.normalized == "market-closed"

    transport = HttpTransport("https://x", client=_mock_transport(five_hundred))
    with pytest.raises(TransportError) as exc:
        transport.call("POST /trade", {})
    assert exc.value.normalized == "rate-limited"


def test_live_adapter_never_raises_past_the_transport():
    """A dead venue becomes a rejection with the normalized word — the
    adapter converts, the relay records, nothing crashes."""
    import httpx

    from app.venues.matchtrader import MatchTraderAdapter
    from app.venues.transports import HttpTransport

    def dead(request):
        raise httpx.ConnectError("venue down")

    adapter = MatchTraderAdapter(HttpTransport("https://x", client=_mock_transport(dead)))
    adapter.connect({})
    response = adapter.place_order({"instrument": "EURUSD", "side": "buy",
                                    "type": "market", "quantity": 0.5})
    assert response["ok"] is False
    assert response["normalized"] == "market-closed"
    assert "unreachable" in response["error"]

    # positions degrade honestly too: empty with the venue unreachable
    assert adapter.positions() == []


def test_connectors_wire_credentials():
    """The venue-connector station's factories: credentials -> a wired
    adapter with the bearer header on the transport."""
    from app.venues.transports import HttpTransport, matchtrader_connector, tradelocker_connector

    mt = matchtrader_connector({"token": "abc", "account_id": 7})
    assert mt.transport.base_url == "https://api.match-trader.com"
    assert mt.transport.headers["Authorization"] == "Bearer abc"
    assert mt.transport.headers["X-Account-Id"] == "7"

    tl = tradelocker_connector({"jwt": "j.w.t"})
    assert tl.transport.headers["Authorization"] == "Bearer j.w.t"
    assert isinstance(tl.transport, HttpTransport)


# -- §21: the Redis pub/sub bridge -----------------------------------------------------

def test_bus_bridges_onto_redis():
    """§21: bridged publishes land on the Redis channel AND deliver
    locally; a broken Redis never kills local delivery."""
    import time

    import fakeredis

    from app.core.events import EventBus

    bus = EventBus()
    redis = fakeredis.FakeRedis()
    bus.bridge_to_redis(redis, "emporion:events")

    got = redis.pubsub()
    got.subscribe("emporion:events")

    bus.publish_sync("fills", {"price": 1.0843})
    time.sleep(0.02)      # the subscriber needs a moment to receive

    message = None
    for _ in range(50):
        m = got.get_message()
        if m is None:
            time.sleep(0.02)
            continue
        if m.get("type") == "message":
            message = m
            break
    assert message is not None, "the bridged publish never reached the channel"
    payload = json.loads(message["data"])
    assert payload["topic"] == "fills"
    assert payload["payload"]["price"] == 1.0843

    # a dead bridge degrades to local-only, never raises
    class DeadRedis:
        def publish(self, *a, **k):
            raise ConnectionError("redis gone")

    bus.bridge_to_redis(DeadRedis(), "emporion:events")
    bus.publish_sync("fills", {"price": 1.0844})     # no raise — the leg fails, not the platform
