"""MT5 adapter tests — request/response mapping against mt5-httpapi contract.

1. MockTransport unit tests: URL routing, bearer auth, retcode handling,
   client_order_id sanitisation, duplicate detection, error wrapping.
2. Live integration test against a real local HTTP server that implements
   the mt5-httpapi surface (proves real-HTTP round trips work).
"""
import asyncio
import json
import threading
from datetime import datetime, timezone

import httpx
import pytest

from app.brokers.base import AdapterContext
from app.brokers.mt5 import MT5HTTPAdapter, sanitize_client_order_id

CTX = AdapterContext(
    account_id="acc-1",
    credentials={"broker": "roboforex", "account": "main", "token": "tok123"},
    base_url="http://mt5.test",
)


def _mock(handler) -> MT5HTTPAdapter:
    return MT5HTTPAdapter(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


# ---------------------------------------------------------------- mocks
def test_url_routing_and_bearer():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"status": "ok", "mode": "live"})

    async def run():
        adapter = _mock(handler)
        await adapter._request(CTX, "GET", "/ping")

    asyncio.run(run())
    assert seen["url"] == "http://mt5.test/roboforex/main/ping"
    assert seen["auth"] == "Bearer tok123"


def test_missing_credentials_raise():
    adapter = MT5HTTPAdapter()
    bad = AdapterContext(account_id="a", credentials={"token": "t"})
    with pytest.raises(Exception):
        asyncio.run(adapter._request(bad, "GET", "/ping"))


def test_get_account_mapping():
    def handler(request):
        assert request.url.path.endswith("/account")
        return httpx.Response(200, json={
            "login": 12345678, "currency": "USD", "balance": 900.0, "equity": 950.0,
            "leverage": 500, "server": "RoboForex-MetaTrader 5", "company": "RoboForex",
        })

    adapter = _mock(handler)
    snap = asyncio.run(adapter.get_account(CTX))
    assert snap.login == "12345678"
    assert snap.equity == 950.0
    assert snap.leverage == 500


def test_positions_type_mapping():
    def handler(request):
        return httpx.Response(200, json=[
            {"ticket": 1, "symbol": "ADAUSD", "type": 0, "volume": 100.0,
             "price_open": 0.3, "price_current": 0.29, "sl": 0.28, "tp": 0.32,
             "profit": -1.0, "comment": "", "time": 1771150554},
            {"ticket": 2, "symbol": "BTCUSD", "type": 1, "volume": 1.0,
             "price_open": 60000, "price_current": 61000, "profit": 1000.0,
             "comment": "", "time": 1771150554},
        ])

    adapter = _mock(handler)
    positions = asyncio.run(adapter.list_positions(CTX))
    assert positions[0].side == "buy"
    assert positions[1].side == "sell"
    assert positions[0].sl == 0.28


def test_place_order_201_done_fills():
    def handler(request):
        body = json.loads(request.content)
        assert request.url.path.endswith("/orders")
        assert body["type"] == "BUY"
        assert body["symbol"] == "ADAUSD"
        assert body["volume"] == 1000
        assert body["client_order_id"] == "rebalance-2026-10-21-01"
        return httpx.Response(201, json={
            "retcode": 10009, "deal": 1, "order": 42094820, "volume": 1000,
            "price": 0.3005, "comment": "Request executed",
        })

    adapter = _mock(handler)
    res = asyncio.run(adapter.place_order(
        CTX, symbol="ADAUSD", side="buy", volume=1000,
        client_order_id="rebalance-2026-10-21-01"))
    assert res.ok and res.position_ticket == "42094820" and res.filled_price == 0.3005


def test_place_order_retcodes_surface_detail():
    def handler(request):
        return httpx.Response(200, json={
            "retcode": 10016, "comment": "Invalid stops"})

    adapter = _mock(handler)
    res = asyncio.run(adapter.place_order(CTX, symbol="X", side="buy", volume=1))
    assert not res.ok and "Invalid stops" in res.detail


def test_place_order_duplicate_detection():
    def handler(request):
        return httpx.Response(200, json={
            "duplicate": True, "client_order_id": "abc",
            "source": "position", "existing": {"ticket": 42}})

    adapter = _mock(handler)
    res = asyncio.run(adapter.place_order(CTX, symbol="X", side="buy", volume=1,
                                          client_order_id="abc"))
    assert res.ok and res.duplicate and res.position_ticket == "42"


def test_pending_order_placed_retcode_10008():
    def handler(request):
        body = json.loads(request.content)
        assert body["type"] == "BUY_LIMIT"
        assert body["price"] == 0.28
        return httpx.Response(200, json={"retcode": 10008, "order": 555,
                                          "comment": "placed"})

    adapter = _mock(handler)
    res = asyncio.run(adapter.place_order(CTX, symbol="ADAUSD", side="buy", volume=10,
                                          order_type="limit", price=0.28))
    assert res.ok and res.order_ticket == "555"


def test_close_position_partial_done_10010_is_ok():
    def handler(request):
        assert request.method == "DELETE"
        return httpx.Response(200, json={"retcode": 10010, "volume": 500,
                                          "price": 0.30, "comment": "done partial"})

    adapter = _mock(handler)
    res = asyncio.run(adapter.close_position(CTX, "42094820", volume=500))
    assert res.ok and res.filled_volume == 500


def test_modify_position_puts_body():
    def handler(request):
        body = json.loads(request.content)
        assert body == {"sl": 0.27, "tp": 0.36}
        return httpx.Response(201, json={"retcode": 10009, "comment": "ok"})

    adapter = _mock(handler)
    res = asyncio.run(adapter.modify_position(CTX, "1", sl=0.27, tp=0.36))
    assert res.ok


def test_history_deals_filter_non_trade():
    def handler(request):
        assert "from" in str(request.url) and "to" in str(request.url)
        return httpx.Response(200, json=[
            {"ticket": 1, "type": 0, "entry": 1, "symbol": "ADAUSD", "volume": 100,
             "price": 0.3, "profit": 5.0, "time": 1771150554, "time_msc": 1771150554509},
            {"ticket": 2, "type": 2, "entry": 0, "symbol": "", "volume": 0,
             "price": 0, "profit": 1000.0, "time": 1771150554},  # balance op
        ])

    adapter = _mock(handler)
    deals = asyncio.run(adapter.get_history_deals(CTX, 0, 9999999999))
    assert len(deals) == 1
    assert deals[0].kind == "exit"


def test_non_json_error_wrapped():
    def handler(request):
        return httpx.Response(502, text="<html>bad gateway</html>")

    adapter = _mock(handler)

    async def run():
        try:
            await adapter._request(CTX, "GET", "/account")
        except Exception:
            pass
        # _json_or_error path through get_account
        resp = await adapter._request(CTX, "GET", "/account")
        try:
            adapter._json_or_error(resp, "account")
            assert False, "should raise"
        except Exception as exc:
            assert "non-JSON" in str(exc)

    asyncio.run(run())


def test_client_order_id_sanitization():
    assert sanitize_client_order_id("ec-c1234567-m999999-fabcdef12") == "ec-c1234567-m999999-fabcdef12"
    long = "a" * 50
    assert len(sanitize_client_order_id(long)) == 31
    weird = "order/with spaces&stuff"
    cleaned = sanitize_client_order_id(weird)
    for ch in cleaned:
        assert ch.isalnum() or ch in "._:-"


def test_transient_503_retry():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, json={"error": "MT5 not initialized"})
        return httpx.Response(200, json={"status": "ok", "mode": "live"})

    adapter = _mock(handler)

    async def run():
        resp = await adapter._request(CTX, "GET", "/ping")
        assert resp.status_code == 200

    asyncio.run(run())
    assert calls["n"] == 2


# ---------------------------------------------------------------- live fake server
def test_live_fake_mt5_server():
    """Spin up a REAL local HTTP server implementing the mt5-httpapi surface
    and drive the adapter over real TCP."""
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class FakeMT5(BaseHTTPRequestHandler):
        def log_message(self, *a):  # silence
            pass

        def _send(self, code, payload):
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.headers.get("Authorization") == "Bearer live-tok":
                self._send(401, {"error": "unauthorized", "code": "UNAUTHORIZED"})
                return
            if self.path.endswith("/ping"):
                self._send(200, {"status": "ok", "mode": "live",
                                 "sdk_threads_alive": 0, "sdk_oldest_alive_s": None})
            elif self.path.endswith("/account"):
                self._send(200, {"login": 42, "currency": "EUR", "balance": 5000.0,
                                 "equity": 5100.0, "leverage": 100,
                                 "server": "Fake-MT5", "company": "Fake"})
            elif self.path.endswith("/positions"):
                self._send(200, [])
            else:
                self._send(404, {"error": "no route"})

        def do_POST(self):
            if not self.headers.get("Authorization") == "Bearer live-tok":
                self._send(401, {"error": "unauthorized"})
                return
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path.endswith("/orders"):
                self._send(201, {"retcode": 10009, "order": 777, "deal": 888,
                                 "volume": body["volume"], "price": 1.1,
                                 "comment": "Request executed"})

    server = HTTPServer(("127.0.0.1", 0), FakeMT5)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = MT5HTTPAdapter(base_url=f"http://127.0.0.1:{port}")
        ctx = AdapterContext(account_id="live-1", credentials={
            "broker": "fake", "account": "demo", "token": "live-tok"})

        async def run():
            snap = await adapter.test_connection(ctx)
            assert snap.balance == 5000.0 and snap.currency == "EUR"
            res = await adapter.place_order(ctx, symbol="EURUSD", side="buy", volume=0.5)
            assert res.ok and res.order_ticket == "777" and res.filled_price == 1.1
            # wrong token -> clean BrokerError
            bad = AdapterContext(account_id="x", credentials={
                "broker": "fake", "account": "demo", "token": "wrong"})
            try:
                await adapter.get_account(bad)
                return "no-error"
            except Exception as exc:
                return f"raised:{type(exc).__name__}"

        outcome = asyncio.run(run())
        assert outcome.startswith("raised:BrokerError"), outcome
    finally:
        server.shutdown()
