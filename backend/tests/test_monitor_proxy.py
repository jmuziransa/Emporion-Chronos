"""The monitor proxy (§16.3, D52) — the same-origin quote panels with the
5-minute cache and the keyless public-source fallback."""

from app.monitor_proxy import MonitorProxy


def test_unknown_endpoint_rejected():
    proxy = MonitorProxy()
    try:
        proxy.quotes("not-an-endpoint")
        assert False, "should raise"
    except ValueError:
        pass


def test_down_instance_falls_back_to_public_source():
    """§16.3: the proxy falls back to the same public sources the relay
    uses when the instance is down — a degraded display, never a trading
    risk."""
    proxy = MonitorProxy(base_url="http://127.0.0.1:1", cache_seconds=300)
    # a keyless endpoint with a fallback
    data = proxy.quotes("list-crypto-quotes")
    assert data["degraded"] is True
    assert data["source"] == "public-fallback" or data["source"] == "unavailable"


def test_five_minute_cache(monkeypatch):
    """The 5-minute cache matches the relay's seed cadence (§16.3)."""
    calls = []

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"quotes": [{"symbol": "EURUSD", "price": 1.0843}]}

    class FakeClient:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, path):
            calls.append(path)
            return FakeResp()

    monkeypatch.setattr("app.monitor_proxy.httpx.Client", FakeClient)
    proxy = MonitorProxy(base_url="http://monitor", cache_seconds=300)
    first = proxy.quotes("list-market-quotes")
    second = proxy.quotes("list-market-quotes")  # cached
    assert first == second
    assert len(calls) == 1, "the second read within the cache window must not call the instance"


def test_cache_expires(monkeypatch):
    calls = []

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"n": len(calls)}

    class FakeClient:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, path):
            calls.append(path)
            return FakeResp()

    monkeypatch.setattr("app.monitor_proxy.httpx.Client", FakeClient)
    proxy = MonitorProxy(base_url="http://monitor", cache_seconds=0)  # no cache
    proxy.quotes("list-market-quotes")
    proxy.quotes("list-market-quotes")
    assert len(calls) == 2
