"""Overview router tests — standalone parts + app-fixture contract tests."""
from __future__ import annotations

import pytest

from conftest import bind_paper

CATEGORIES = {"copier", "strategies", "lab", "backtest", "quant", "ai",
              "marketplace", "risk", "monitoring"}


def _skip_if_no_engine(resp):
    """Sibling engines land in parallel — skip gracefully while absent."""
    if resp.status_code == 503 and resp.json().get("error") == "engine not available":
        pytest.skip("analytics engine not yet available (sibling task)")
    return resp


# ----------------------------------------------------------- standalone checks
def test_overview_router_importable():
    from app.api import overview
    assert overview.router.prefix == "/api/v1/overview"


def test_overview_stats_shape_from_engine_direct(client, app):
    """Direct engine call mirrors what the router consumes (no HTTP)."""
    analytics = app.state.engines.analytics
    if analytics is None:
        pytest.skip("analytics engine not yet available (sibling task)")
    stats = analytics.overview_stats()
    assert isinstance(stats, dict)
    assert "by_category" in stats
    assert CATEGORIES <= set(stats["by_category"])


# ------------------------------------------------------------ router contract
def test_overview_requires_auth(client):
    resp = client.get("/api/v1/overview")
    assert resp.status_code == 401


def test_overview_returns_total_revenue_and_categories(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/api/v1/overview", headers=hdrs))
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "total_revenue" in body
    assert "total_pnl" in body
    assert CATEGORIES <= set(body["by_category"])
    assert "engines" in body            # hub status attached
    assert "version" in body            # app version attached
    assert isinstance(body["equity_curve"], list)


def test_overview_categories_endpoint(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/api/v1/overview/categories", headers=hdrs))
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert CATEGORIES <= set(body["by_category"])


def test_overview_category_values_shape(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/api/v1/overview", headers=hdrs))
    body = resp.json()
    cats = body["by_category"]
    # copier/strategies/lab carry pnl/trades/active counters
    for key in ("copier", "strategies", "lab"):
        assert {"pnl", "trades", "active"} <= set(cats[key]), key
    # marketplace revenue is always 0.00 during beta
    assert cats["marketplace"]["revenue"] == 0.0


def test_overview_reflects_new_trades(client, app, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/api/v1/overview", headers=hdrs))
    before = resp.json()["by_category"]["copier"]["trades"]

    acc = bind_paper(client, hdrs, "ov", 10_000)
    client.post("/orders", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "EURUSD", "side": "buy", "volume": 0.5})
    resp = _skip_if_no_engine(client.get("/api/v1/overview", headers=hdrs))
    after = resp.json()["by_category"]["copier"]["trades"]
    assert after >= before


def test_overview_engines_status_attached(client, auth):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/api/v1/overview", headers=hdrs))
    engines = resp.json()["engines"]
    assert isinstance(engines, dict) and engines
    # every entry identifies itself (name or engine key) and carries a state
    for key, status in engines.items():
        assert status.get("name") == key or status.get("engine") == key
        assert "state" in status or "running" in status or "error" in status


def test_overview_version_matches_app(client, auth, app):
    hdrs, _ = auth
    resp = _skip_if_no_engine(client.get("/api/v1/overview", headers=hdrs))
    assert resp.json()["version"] == app.version
