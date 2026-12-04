"""v3 API surface tests — every new endpoint group, happy-path + shapes.

Engine-dependent paths skip gracefully while sibling engine tasks land
(``503 engine not available`` → skip), so this suite is green during the
parallel build and asserts the full contract once engines are present.
"""
from __future__ import annotations

import pytest


def _skip_if_no_engine(resp):
    if resp.status_code == 503 and resp.json().get("error") == "engine not available":
        pytest.skip("engine not yet available (sibling task)")
    return resp


def _has_webhook_seed(client, db) -> bool:
    """True when the demo webhook strategy (demo-secret) is seeded."""
    row = db.one("SELECT 1 FROM lab_strategies WHERE kind='webhook' LIMIT 1")
    return row is not None


# ───────────────────────────────────────────────────────────── lab strategies
def test_lab_strategies_list_empty_then_created(client, auth):
    hdrs, _ = auth
    resp = client.get("/api/v1/lab/strategies", headers=hdrs)
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "strategies": [], "total": 0}

    resp = client.post("/api/v1/lab/strategies", headers=hdrs, json={
        "name": "MA cross", "kind": "builder",
        "config": {"rules": [{"if": {"left": "rsi_14", "op": "<", "right": 30},
                              "then": {"action": "buy", "size_pct": 2}}]},
        "symbol": "EURUSD", "timeframe": "1h"})
    assert resp.status_code == 201
    strat = resp.json()["strategy"]
    assert strat["kind"] == "builder" and strat["symbol"] == "EURUSD"

    listing = client.get("/api/v1/lab/strategies", headers=hdrs).json()
    assert listing["total"] == 1


def test_lab_strategy_validation_and_patch_delete(client, auth):
    hdrs, _ = auth
    assert client.post("/api/v1/lab/strategies", headers=hdrs, json={
        "name": "bad", "kind": "nonsense"}).status_code == 422

    sid = client.post("/api/v1/lab/strategies", headers=hdrs, json={
        "name": "s", "kind": "builder"}).json()["strategy"]["id"]
    resp = client.patch(f"/api/v1/lab/strategies/{sid}", headers=hdrs,
                        json={"name": "renamed", "timeframe": "4h"})
    assert resp.status_code == 200
    assert resp.json()["strategy"]["name"] == "renamed"
    assert client.get(f"/api/v1/lab/strategies/{sid}", headers=hdrs).status_code == 200
    assert client.delete(f"/api/v1/lab/strategies/{sid}", headers=hdrs).json()["ok"]
    assert client.get(f"/api/v1/lab/strategies/{sid}", headers=hdrs).status_code == 404


def test_lab_strategy_user_isolation(client, auth, auth2):
    hdrs, _ = auth
    hdrs2, _ = auth2
    sid = client.post("/api/v1/lab/strategies", headers=hdrs, json={
        "name": "mine", "kind": "builder"}).json()["strategy"]["id"]
    assert client.get(f"/api/v1/lab/strategies/{sid}", headers=hdrs2).status_code == 404


def test_lab_activate_deactivate_test(client, auth):
    hdrs, _ = auth
    sid = client.post("/api/v1/lab/strategies", headers=hdrs, json={
        "name": "mr", "kind": "builder",
        "config": {"rules": [], "exit_rules": []},
        "symbol": "EURUSD"}).json()["strategy"]["id"]
    resp = _skip_if_no_engine(
        client.post(f"/api/v1/lab/strategies/{sid}/activate", headers=hdrs))
    assert resp.status_code == 200 and resp.json()["ok"]
    resp = _skip_if_no_engine(
        client.post(f"/api/v1/lab/strategies/{sid}/test", headers=hdrs))
    assert resp.status_code == 200
    assert "intents" in resp.json() or "logs" in resp.json()
    resp = _skip_if_no_engine(
        client.post(f"/api/v1/lab/strategies/{sid}/deactivate", headers=hdrs))
    assert resp.status_code == 200


def test_lab_webhook_public_and_secret_validated(client, app):
    """PUBLIC endpoint: no auth header; demo-secret works only when seeded."""
    db = app.state.db
    if not _has_webhook_seed(client, db):
        pytest.skip("seeded webhook strategy missing (seed disabled)")
    resp = client.post("/api/v1/lab/webhook", json={
        "secret": "demo-secret", "symbol": "EURUSD", "side": "buy",
        "price": 1.085, "size": 0.2})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body.get("signal_id")
    # wrong secret is rejected politely
    bad = client.post("/api/v1/lab/webhook", json={
        "secret": "nope", "symbol": "EURUSD", "side": "buy"})
    assert bad.status_code in (200, 401, 403)
    assert bad.json().get("ok") is False


def test_lab_webhook_tradingview_shape(client, app):
    db = app.state.db
    if not _has_webhook_seed(client, db):
        pytest.skip("seeded webhook strategy missing (seed disabled)")
    resp = client.post("/api/v1/lab/webhook", json={
        "passphrase": "demo-secret", "action": "buy",
        "ticker": "FX:EURUSD", "price": "1.086", "quantity": "0.1"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_lab_signals_and_runners(client, auth):
    hdrs, _ = auth
    resp = client.get("/api/v1/lab/signals", headers=hdrs)
    assert resp.status_code == 200 and isinstance(resp.json()["signals"], list)

    resp = client.post("/api/v1/lab/runners", headers=hdrs, json={
        "name": "rust-runner", "endpoint_url": "http://127.0.0.1:9911/evaluate"})
    assert resp.status_code == 201
    rid = resp.json()["runner"]["id"]
    runners = client.get("/api/v1/lab/runners", headers=hdrs).json()
    assert runners["total"] == 1
    assert client.delete(f"/api/v1/lab/runners/{rid}", headers=hdrs).json()["ok"]


# ────────────────────────────────────────────────────────────────── backtests
def test_backtests_crud_and_run(client, auth):
    hdrs, _ = auth
    resp = client.post("/api/v1/backtests", headers=hdrs, json={
        "name": "bt", "symbol": "EURUSD", "timeframe": "1h"})
    assert resp.status_code == 201
    bid = resp.json()["backtest"]["id"]
    assert resp.json()["backtest"]["status"] == "queued"

    resp = _skip_if_no_engine(client.post(f"/api/v1/backtests/{bid}/run", headers=hdrs))
    assert resp.status_code == 200 and resp.json()["ok"]

    resp = client.get(f"/api/v1/backtests/{bid}/result", headers=hdrs)
    assert resp.status_code == 200
    assert {"metrics", "robustness", "status"} <= set(resp.json())
    assert client.get(f"/api/v1/backtests/{bid}/trades", headers=hdrs).json()["trades"] is not None
    assert isinstance(
        client.get(f"/api/v1/backtests/{bid}/equity", headers=hdrs).json()["points"], list)

    listing = client.get("/api/v1/backtests", headers=hdrs).json()
    assert listing["total"] == 1
    assert client.delete(f"/api/v1/backtests/{bid}", headers=hdrs).json()["ok"]


# ──────────────────────────────────────────────────────────────────── quant
def test_quant_jobs_and_factors_catalog(client, auth):
    hdrs, _ = auth
    resp = client.post("/api/v1/quant/jobs", headers=hdrs, json={
        "kind": "factors", "params": {"symbol": "EURUSD"}})
    assert resp.status_code == 201
    jid = resp.json()["job"]["id"]
    assert client.get(f"/api/v1/quant/jobs/{jid}", headers=hdrs).status_code == 200
    assert client.get("/api/v1/quant/jobs", headers=hdrs).json()["total"] == 1

    resp = _skip_if_no_engine(client.post(f"/api/v1/quant/jobs/{jid}/run", headers=hdrs))
    assert resp.status_code == 200

    resp = client.get("/api/v1/quant/factors/catalog", headers=hdrs)
    assert resp.status_code == 200
    factors = resp.json()["factors"]
    assert len(factors) >= 8
    assert any(f["id"] == "momentum_6" for f in factors)


def test_quant_pairs_analyze(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.post("/api/v1/quant/pairs/analyze", headers=hdrs,
                                          json={"symbol_a": "EURUSD",
                                                "symbol_b": "GBPUSD",
                                                "timeframe": "1h"}))
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["symbol_a"] == "EURUSD"


# ──────────────────────────────────────────────────────────────────────── ai
def test_ai_committee_agents_mcp_guardrails(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.post("/api/v1/ai/committee/run", headers=hdrs,
                                          json={"topic": "EURUSD week outlook",
                                                "context": {}}))
    assert resp.status_code == 200
    assert "verdict" in resp.json() or "rounds" in resp.json()

    resp = client.get("/api/v1/ai/agents", headers=hdrs)
    assert resp.status_code == 200
    agents = resp.json()["agents"]
    assert len(agents) >= 5                       # 5-analyst contract
    # agents identify themselves via id / name / role (engine shape may vary)
    tokens = {str(a.get("id") or a.get("name") or a.get("role") or "").lower()
              for a in agents}
    assert {"fundamental", "technical", "sentiment", "quant", "risk"} <= tokens

    resp = client.get("/api/v1/ai/mcp", headers=hdrs)
    assert resp.status_code == 200
    tools = resp.json()["tools"]
    assert {"list_accounts", "get_portfolio", "read_market", "run_backtest",
            "place_paper_order", "list_strategies", "get_risk_state",
            "send_alert"} <= {t["name"] for t in tools}

    assert client.get("/api/v1/ai/runs", headers=hdrs).status_code == 200
    resp = client.get("/api/v1/ai/guardrails", headers=hdrs)
    assert resp.status_code == 200
    assert "guardrails" in resp.json()
    assert resp.json()["guardrails"]["live_requires_approval"] is True


def test_ai_mcp_invoke_unknown_tool_404(client, auth):
    hdrs, _ = auth
    resp = client.post("/api/v1/ai/mcp/tools/not_a_tool/invoke", headers=hdrs,
                       json={"args": {}})
    assert resp.status_code == 404


# ────────────────────────────────────────────────────────────────── marketplace
def test_marketplace_flow(client, auth, auth2):
    hdrs, _ = auth
    hdrs2, _ = auth2
    resp = client.post("/api/v1/marketplace/listings", headers=hdrs, json={
        "title": "Alpha", "kind": "strategy", "description": "demo"})
    assert resp.status_code == 201
    lid = resp.json()["listing"]["id"]

    assert client.get("/api/v1/marketplace/listings", headers=hdrs).json()["total"] == 1
    resp = _skip_if_no_engine(
        client.post(f"/api/v1/marketplace/listings/{lid}/verify", headers=hdrs))
    assert resp.status_code == 200
    # subscribe as the OTHER user (sellers cannot subscribe to their own)
    resp = _skip_if_no_engine(
        client.post(f"/api/v1/marketplace/listings/{lid}/subscribe", headers=hdrs2))
    assert resp.status_code == 200
    subs = client.get("/api/v1/marketplace/subscriptions", headers=hdrs2).json()
    assert subs["total"] >= 1
    resp = _skip_if_no_engine(
        client.post(f"/api/v1/marketplace/listings/{lid}/unsubscribe", headers=hdrs2))
    assert resp.status_code == 200

    resp = client.get("/api/v1/marketplace/leaderboard?scope=all", headers=hdrs)
    assert resp.status_code == 200 and "entries" in resp.json()

    # seller-only edits
    assert client.patch(f"/api/v1/marketplace/listings/{lid}", headers=hdrs2,
                        json={"title": "stolen"}).status_code == 403


# ───────────────────────────────────────────────────────────────── notifications
def test_notifications_channels_test_outbox(client, auth):
    hdrs, _ = auth
    resp = client.post("/api/v1/notifications/channels", headers=hdrs, json={
        "kind": "telegram", "label": "My TG", "config": {}})
    assert resp.status_code == 201
    cid = resp.json()["channel"]["id"]
    assert client.get("/api/v1/notifications/channels", headers=hdrs).json()["total"] == 1

    resp = _skip_if_no_engine(client.post("/api/v1/notifications/test", headers=hdrs,
                                          json={"kind": "telegram"}))
    assert resp.status_code == 200

    outbox = client.get("/api/v1/notifications/outbox", headers=hdrs).json()
    assert outbox["ok"] and isinstance(outbox["outbox"], list)

    assert client.patch(f"/api/v1/notifications/channels/{cid}", headers=hdrs,
                        json={"enabled": False}).status_code == 200
    assert client.delete(f"/api/v1/notifications/channels/{cid}",
                         headers=hdrs).json()["ok"]


# ──────────────────────────────────────────────────────────────────── billing
def test_billing_plans_subscription_usage(client, auth):
    hdrs, _ = auth
    resp = client.get("/api/v1/billing/plans", headers=hdrs)
    assert resp.status_code == 200
    plans = resp.json()["plans"]
    codes = {p["code"] for p in plans}
    assert {"free", "pro", "enterprise"} <= codes
    assert all(p["price_monthly"] == 0.0 for p in plans)   # beta: all $0

    resp = _skip_if_no_engine(client.post("/api/v1/billing/subscribe", headers=hdrs,
                                          json={"plan_code": "pro"}))
    assert resp.status_code == 200
    sub = client.get("/api/v1/billing/subscription", headers=hdrs).json()["subscription"]
    assert sub is not None and sub.get("plan", {}).get("code") == "pro"

    assert client.get("/api/v1/billing/invoices", headers=hdrs).status_code == 200
    usage = client.get("/api/v1/billing/usage", headers=hdrs).json()
    assert usage["ok"] and "period" in usage
    summary = client.get("/api/v1/billing/summary", headers=hdrs).json()
    assert summary["ok"]


def test_billing_unknown_plan_404(client, auth):
    hdrs, _ = auth
    resp = client.post("/api/v1/billing/subscribe", headers=hdrs,
                       json={"plan_code": "diamond"})
    assert resp.status_code == 404


# ─────────────────────────────────────────────────────────────────── automation
def test_automation_rules_validation_and_test(client, auth):
    hdrs, _ = auth
    # invalid metric + invalid action rejected
    assert client.post("/api/v1/automation/rules", headers=hdrs, json={
        "name": "bad", "trigger": {"metric": "moon_phase", "op": ">", "value": 1},
        "actions": [{"type": "close_all"}]}).status_code == 422
    assert client.post("/api/v1/automation/rules", headers=hdrs, json={
        "name": "bad", "trigger": {"metric": "equity", "op": ">", "value": 1},
        "actions": [{"type": "self_destruct"}]}).status_code == 422

    resp = client.post("/api/v1/automation/rules", headers=hdrs, json={
        "name": "dd guard",
        "trigger": {"metric": "daily_drawdown_pct", "op": ">", "value": 5},
        "actions": [{"type": "close_all"}, {"type": "notify", "subject": "s",
                                            "body": "b"}]})
    assert resp.status_code == 201
    rid = resp.json()["rule"]["id"]
    assert client.get("/api/v1/automation/rules", headers=hdrs).json()["total"] == 1

    resp = _skip_if_no_engine(
        client.post(f"/api/v1/automation/rules/{rid}/test", headers=hdrs))
    assert resp.status_code == 200

    assert client.get("/api/v1/automation/runs", headers=hdrs).status_code == 200
    assert client.delete(f"/api/v1/automation/rules/{rid}", headers=hdrs).json()["ok"]


# ────────────────────────────────────────────────────────────────── integrations
def test_integrations_registry_endpoints(client, auth):
    hdrs, _ = auth
    resp = client.get("/api/v1/integrations", headers=hdrs)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 40

    resp = client.get("/api/v1/integrations/yfinance", headers=hdrs)
    assert resp.status_code == 200
    assert resp.json()["adapter"]["status"] == "built_in"
    assert client.get("/api/v1/integrations/unknown-thing", headers=hdrs).status_code == 404

    resp = client.get("/api/v1/integrations/mcp-catalog", headers=hdrs)
    assert resp.status_code == 200
    assert len(resp.json()["catalog"]) == 6

    resp = _skip_if_no_engine(client.get("/api/v1/integrations/worldmonitor", headers=hdrs))
    assert resp.status_code == 200


# ───────────────────────────────────────────────────────────────────── bridges
def test_bridges_status_and_terminals(client, admin, auth):
    hdrs, _ = auth
    resp = client.get("/api/v1/bridges/status", headers=hdrs)
    assert resp.status_code == 200
    platforms = resp.json()["platforms"]
    assert set(platforms) == {"mt5", "mt4"}
    assert platforms["mt5"]["display_name"] == "MetaTrader 5"
    assert "pending_commands" in platforms["mt5"]
    assert "last_events" in platforms["mt5"]

    # terminals listing is admin-only (admin registered first -> real admin)
    assert client.get("/api/v1/bridges/terminals", headers=hdrs).status_code == 403
    admin_hdrs, _ = admin
    resp = client.get("/api/v1/bridges/terminals", headers=admin_hdrs)
    assert resp.status_code == 200 and resp.json()["ok"]


# ─────────────────────────────────────────────────────────────── market (v3)
def test_market_sentiment_and_history(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/market/sentiment", headers=hdrs))
    assert resp.status_code == 200
    body = resp.json()
    assert "fear_greed" in body                      # data-engine contract

    resp = client.get("/market/sentiment/history?limit=50", headers=hdrs)
    assert resp.status_code == 200
    assert isinstance(resp.json()["snapshots"], list)


# ──────────────────────────────────────────────────────────────── auth basics
def test_all_groups_require_auth(client):
    for path in ("/api/v1/lab/strategies", "/api/v1/backtests",
                 "/api/v1/quant/jobs", "/api/v1/marketplace/listings",
                 "/api/v1/notifications/channels", "/api/v1/billing/plans",
                 "/api/v1/automation/rules", "/api/v1/integrations",
                 "/api/v1/bridges/status"):
        assert client.get(path).status_code == 401, path
    # the webhook stays PUBLIC
    assert client.post("/api/v1/lab/webhook", json={}).status_code != 401
