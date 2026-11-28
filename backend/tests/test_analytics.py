"""Analytics + market + events tests."""
from conftest import bind_paper, make_copier


def _trade_cycle_close(client, app, hdrs, acc_id, symbol="EURUSD", side="buy", vol=0.5):
    import asyncio

    resp = client.post("/orders", headers=hdrs, json={
        "account_id": acc_id, "symbol": symbol, "side": side, "volume": vol})
    pos = resp.json()["position"]
    client.post(f"/positions/{pos['id']}/close", headers=hdrs, json={})
    asyncio.run(app.state.engine.run_cycle())  # snapshot equity


def test_analytics_overview_after_trades(client, app, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "Main", 10_000)
    _trade_cycle_close(client, app, hdrs, acc["id"])

    resp = client.get("/analytics/overview", headers=hdrs)
    assert resp.status_code == 200
    data = resp.json()
    assert data["accounts"] == 1
    assert data["trades"] == 1
    assert data["total_initial"] == 10_000
    assert data["per_account"][0]["label"] == "Main"
    # 0.5-lot EURUSD round trip costs ~$10.86 in paper spread (2 x 0.000108)
    assert -15 <= data["per_account"][0]["realized_pl"] <= 1


def test_equity_curve_points(client, app, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs)
    _trade_cycle_close(client, app, hdrs, acc["id"])
    points = client.get("/analytics/equity-curve", headers=hdrs).json()["points"]
    assert len(points) >= 1
    assert "equity" in points[0]


def test_history_deals(client, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs)
    resp = client.post("/orders", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "EURUSD", "side": "buy", "volume": 0.1})
    pos = resp.json()["position"]
    client.post(f"/positions/{pos['id']}/close", headers=hdrs, json={})
    deals = client.get("/history/deals", headers=hdrs).json()["deals"]
    kinds = {d["kind"] for d in deals}
    assert kinds == {"entry", "exit"}


def test_sentiments_from_open_positions(client, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs)
    client.post("/orders", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "EURUSD", "side": "buy", "volume": 0.6})
    client.post("/orders", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "EURUSD", "side": "sell", "volume": 0.2})
    s = client.get("/market/sentiments", headers=hdrs).json()["sentiments"]
    eur = [x for x in s if x["symbol"] == "EURUSD"]
    assert eur and eur[0]["long_pct"] == 75.0
    assert eur[0]["short_pct"] == 25.0


def test_calendar_and_news(client, auth):
    hdrs, _ = auth
    cal = client.get("/market/calendar", headers=hdrs).json()
    assert cal["sample"] is True and len(cal["events"]) >= 1
    news = client.get("/market/news", headers=hdrs).json()
    assert len(news["items"]) >= 1


def test_events_feed_records_lifecycle(client, auth):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs)
    resp = client.post("/orders", headers=hdrs, json={
        "account_id": acc["id"], "symbol": "XAUUSD", "side": "buy", "volume": 0.1})
    pos = resp.json()["position"]
    client.post(f"/positions/{pos['id']}/close", headers=hdrs, json={})

    events = client.get("/events/recent?limit=50", headers=hdrs).json()["events"]
    types = [e["type"] for e in events]
    assert "order.submitted" in types
    assert "position.opened" in types
    assert "position.closed" in types
    # since_id pagination
    mid = events[len(events) // 2]["id"]
    newer = client.get(f"/events/recent?since_id={mid}", headers=hdrs).json()["events"]
    assert all(e["id"] > mid for e in newer)


def test_ws_live_events(client, auth):
    hdrs, user = auth
    tokens = client.post("/auth/login", json={
        "email": user["email"], "password": "supersecret1"}).json()
    # connect WS with JWT
    with client.websocket_connect(
            f"/events/ws?token={tokens['access_token']}") as ws:
        # trigger an event via REST
        resp = client.post("/auth/register", json={
            "email": "ws-other@x.com", "password": "supersecret1"})
        # our own event: bind an account
        client.post("/accounts", headers=hdrs, json={
            "platform": "paper", "label": "WS", "credentials": {"starting_balance": 100}})
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "account.bound"
        assert msg["payload"]["label"] == "WS"


import json  # noqa: E402  (used in ws test)
