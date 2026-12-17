"""Phase 3: the builder's round-trip converters (§36.3/§36.5), the MCP
grant table (§59), the signed webhooks (§60), the marketplace's 70/30
and the certificates (§37), and the portfolio + FIFO tax lots (§39)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.engines.certificates import (build_certificate, composite_risk_score,
                                      purchase_split, verify_certificate)
from app.engines.strategy_builder import emit_mql5, emit_pine, spec_from_any
from app.engines.webhooks import build_payload, sign_payload
from app.main import app
from app.models.community import StrategyListing, WebhookDelivery, WebhookEndpoint
from app.models.trading import Fill, Order, Venue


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
    a = Account(user_id=user.id, venue_id=venue.id, label="acct",
                environment="paper", api_enabled=True)
    db.add(a)
    db.commit()
    return a


SPEC = {
    "name": "trend-basic", "timeframe": "M15",
    "entry": {"when": [{"kind": "sma_cross", "fast": 3, "slow": 8}]},
    "exit": {"when": [{"kind": "sma_cross", "fast": 3, "slow": 8}]},
    "risk": {"qty": 0.1},
}


# -- §36.3/§36.5: the builder and its converters -----------------------------------

def test_builder_emits_and_the_round_trip_holds():
    """Every artifact (Pine v5, Pine v6, MQL5) carries the spec, and
    parsing it back reproduces the spec exactly — §36.5's honest round
    trip: one spec, many targets, no drift."""
    for source in (emit_pine(SPEC, version=5), emit_pine(SPEC, version=6),
                   emit_mql5(SPEC)):
        assert spec_from_any(source) == SPEC


def test_builder_pine_versions_and_structure():
    v5 = emit_pine(SPEC, version=5)
    v6 = emit_pine(SPEC, version=6)
    assert "//@version=5" in v5 and "//@version=6" in v6
    assert 'strategy("trend-basic"' in v5
    assert "sma(close, 3) > sma(close, 8)" in v5
    assert "qty=0.1" in v5


def test_builder_rejects_unknown_blocks():
    bad = {**SPEC, "entry": {"when": [{"kind": "mystery"}]}}
    with pytest.raises(ValueError):
        emit_pine(bad)


def test_compile_api_reports_round_trip(client, auth):
    resp = client.post("/api/strategies/compile/pine", headers=auth, json=SPEC)
    assert resp.status_code == 200, resp.text
    assert resp.json()["round_trip"] is True
    assert "strategy(" in resp.json()["source"]

    resp = client.post("/api/strategies/compile/mql5", headers=auth, json=SPEC)
    assert resp.status_code == 200 and resp.json()["round_trip"] is True
    assert "OnTick" in resp.json()["source"]


# -- §37: the marketplace and the certificates ---------------------------------------

def test_purchase_split_is_seventy_thirty():
    """§37: the author keeps 70%; the platform's 30% rounds DOWN — the
    author's side keeps the remainder."""
    for price in (0, 999, 10_000, 33_333):
        author, platform = purchase_split(price)
        assert author + platform == price
        assert platform == price * 30 // 100     # the platform rounds down


def test_marketplace_buy_records_the_split(client, auth, db, user):
    listing = StrategyListing(author_id=user.id, name="trend", spec=SPEC,
                              price_cents=9_999)
    db.add(listing)
    db.commit()

    resp = client.post(f"/api/marketplace/listings/{listing.id}/buy", headers=auth)
    assert resp.status_code == 201
    body = resp.json()
    assert body["price_cents"] == 9_999
    assert body["author_share_cents"] + body["platform_share_cents"] == 9_999
    assert body["platform_share_cents"] == 2_999       # 30% rounds down
    assert body["author_share_cents"] == 7_000        # the author keeps the remainder


def test_certificate_worked_example_and_integrity():
    """§37.1's worked example (calc_v5's fixture): 12% drawdown, 4
    loss days over a 60-day record, 12%-of-spread slippage -> 33.0
    points, the low band."""
    score, band = composite_risk_score(12.0, 4, 60, 12.0)
    assert score == 33.0, score
    assert band == "low"

    certificate = build_certificate(user_id=1, account_id=2, record_days=60,
                                     max_drawdown_pct=12.0, daily_loss_days=4,
                                     slippage_pct_of_spread=12.0,
                                     total_trades=50, win_rate_pct=48.0)
    assert certificate["composite_score"] == 33.0
    assert certificate["truth_label"] == "declared"
    assert verify_certificate(certificate) is True

    # a tampered input fails the integrity hash
    tampered = {**certificate, "composite_score": 1.0}
    assert verify_certificate(tampered) is False


def test_certificate_api_needs_a_record(client, auth, db, account):
    resp = client.post(f"/api/accounts/{account.id}/certificate", headers=auth)
    assert resp.status_code == 422        # no journal -> nothing to certify


# -- §59: the MCP surface and its grants -----------------------------------------------

def test_mcp_lists_tools_without_a_grant(client, auth):
    resp = client.post("/api/mcp", headers=auth,
                       json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp.status_code == 200
    tools = {t["name"] for t in resp.json()["result"]["tools"]}
    assert {"read_positions", "place_intent", "list_accounts"} <= tools


def test_mcp_denies_without_a_grant(client, auth, db, account):
    """§59: the default is NOTHING. No grant, no positions."""
    resp = client.post("/api/mcp", headers=auth, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "read_positions",
                   "arguments": {"account_id": account.id}}})
    body = resp.json()
    assert body["error"]["code"] == 403
    assert "no grant" in body["error"]["message"]


def test_mcp_grant_then_scoped_action_then_revocation(client, auth, db, account, hot):
    # grant read_positions scoped to the account
    resp = client.post("/api/mcp/grants", headers=auth,
                       json={"tool": "read_positions", "account_id": account.id})
    grant_id = resp.json()["id"]

    resp = client.post("/api/mcp", headers=auth, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "read_positions",
                   "arguments": {"account_id": account.id}}})
    assert resp.json()["result"] == []          # no positions yet — honest empty

    # an ungranted tool still denies (the grant is per-tool)
    resp = client.post("/api/mcp", headers=auth, json={
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "place_intent", "arguments": {}}})
    assert resp.json()["error"]["code"] == 403

    # revocation is instant and total (§59)
    client.delete(f"/api/mcp/grants/{grant_id}", headers=auth)
    resp = client.post("/api/mcp", headers=auth, json={
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": "read_positions",
                   "arguments": {"account_id": account.id}}})
    assert resp.json()["error"]["code"] == 403


# -- §60: the signed webhooks ------------------------------------------------------------

def test_webhook_signature_over_exact_bytes():
    body = build_payload("fill", {"price": 1.0843})
    sig = sign_payload("the-secret", body)
    import hashlib
    import hmac

    expected = hmac.new(b"the-secret", body.encode(), hashlib.sha256).hexdigest()
    assert sig == expected
    assert json.loads(body)["version"] == 1
    assert json.loads(body)["data"]["price"] == 1.0843


def test_webhook_dispatch_records_every_attempt(client, auth, db, user):
    endpoint = WebhookEndpoint(user_id=user.id, url="http://127.0.0.1:9/unreachable",
                               secret="s1", events={"test": True})
    db.add(endpoint)
    db.commit()

    calls = []

    def fake_post(url, body, signature):
        calls.append((url, body, signature))
        return 200, None

    from app.engines.webhooks import WebhookDispatcher

    sent = WebhookDispatcher(db, http_post=fake_post).dispatch("test", {"x": 1})
    assert sent == 1
    delivery = db.query(WebhookDelivery).one()
    assert delivery.status == "sent" and delivery.response_status == 200
    assert calls and calls[0][2] == sign_payload("s1", calls[0][1])

    # a failing receiver is recorded, not silently dropped
    def failing_post(url, body, signature):
        return None, "connection refused"

    sent = WebhookDispatcher(db, http_post=failing_post).dispatch("test", {"x": 2})
    assert sent == 0
    failed = db.query(WebhookDelivery).order_by(WebhookDelivery.id.desc()).first()
    assert failed.status == "failed" and "refused" in failed.error


def test_webhook_endpoint_api_and_test_ping(client, auth, db, user):
    resp = client.post("/api/webhooks", headers=auth,
                       json={"url": "https://example.com/hook", "events": {"test": True}})
    assert resp.status_code == 201
    assert len(resp.json()["secret"]) >= 32

    resp = client.post("/api/webhooks/1/test", headers=auth)
    assert resp.status_code == 200 and resp.json()["sent"] in (0, 1)

    listing = client.get("/api/webhooks", headers=auth).json()
    assert listing[0]["url"] == "https://example.com/hook"


# -- §39: the portfolio and the FIFO tax lots ----------------------------------------------

def _fill(db, account, order_side, qty, price, instrument="EURUSD"):
    order = Order(account_id=account.id, instrument=instrument, side=order_side,
                  type="market", quantity=qty, status="filled",
                  surface="ticket", client_order_id=f"ec-{order_side}-{qty}-{price}")
    db.add(order)
    db.flush()
    db.add(Fill(order_id=order.id, qty=qty, price=price))
    db.commit()


def test_fifo_tax_report_matches_lots_in_order(client, auth, db, account):
    _fill(db, account, "buy", 1.0, 1.0800)
    _fill(db, account, "buy", 1.0, 1.0900)
    _fill(db, account, "sell", 1.5, 1.1000)      # FIFO: 1.0 @ 1.08 + 0.5 @ 1.09
    _fill(db, account, "sell", 0.5, 1.0700)      # consumes the rest of lot 2

    from app.engines.portfolio import fifo_tax_report

    report = fifo_tax_report(db, account.user_id, account.id)
    gains = round(sum(d.gain for d in report.disposals), 6)
    # (1.10-1.08)*1.0 + (1.10-1.09)*0.5 + (1.07-1.09)*0.5 = 0.02 - 0.01 + 0.005... 
    assert gains == pytest.approx(0.02 + 0.005 + -0.01)
    assert report.realized_gain == pytest.approx(gains)

    # the CSV carries every disposal
    lines = report.csv().strip().splitlines()
    assert lines[0].startswith("instrument,qty")
    assert len(lines) == 1 + len(report.disposals)


def test_portfolio_view_aggregates_and_labels(client, auth, db, user, account):
    from app.engines.portfolio import portfolio_view

    _fill(db, account, "buy", 0.5, 1.0800)
    position = __import__("app.models.trading", fromlist=["Position"]).Position(
        account_id=account.id, instrument="EURUSD", qty=0.5, avg_price=1.08,
        status="open", truth_label="computed")
    db.add(position)
    db.commit()

    view = portfolio_view(db, user.id)
    assert view["accounts"] >= 1
    assert view["open_positions"][0]["instrument"] == "EURUSD"
    assert view["open_positions"][0]["venue"] == "paper"
    assert view["exposure_by_venue"]["paper"] == 0.5


def test_tax_report_csv_endpoint(client, auth, db, account):
    _fill(db, account, "buy", 1.0, 1.0800)
    _fill(db, account, "sell", 1.0, 1.0900)
    resp = client.get("/api/tax/report", headers=auth)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "instrument" in resp.text
