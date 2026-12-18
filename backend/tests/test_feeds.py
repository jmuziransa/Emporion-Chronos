"""The feeds' tests (§50): every feed drives the SAME motion — a tick in,
the gate's verdict out, the ring updated — and each status tells the
truth about itself, including what it did NOT ingest.
"""

from __future__ import annotations

import time

import pytest

from app.feeds.demo import DemoFeed
from app.feeds.ws import WsFeed, _parse_map
from app.feeds.registry import FeedRegistry


class FakePipeline:
    """Records ingest_raw calls — the contract every feed must honor."""

    def __init__(self):
        self.ticks: list[tuple] = []

    def ingest_raw(self, symbol, ts_ms, bid=None, ask=None, last=None,
                   volume=0.0, connection_id=None):
        self.ticks.append((symbol, ts_ms, bid, ask, last, volume, connection_id))


# -- the demo feed ------------------------------------------------------------

def test_demo_feed_is_deterministic():
    """The same (symbol, second) produces the same tick — restart the feed,
    replay the second, the same price. Bars from it are reproducible."""
    a = DemoFeed()
    b = DemoFeed()
    base = a.base_price("EURUSD")
    slot = 1000
    t1 = a._tick_for("EURUSD", slot, base, base)
    t2 = b._tick_for("EURUSD", slot, base, base)
    assert t1 == t2


def test_demo_feed_pumps_through_the_pipeline():
    p = FakePipeline()
    f = DemoFeed()
    f.start(p, ["EURUSD", "XAUUSD"])
    n = f.pump()
    assert n == 2
    assert len(p.ticks) == 2
    assert {t[0] for t in p.ticks} == {"EURUSD", "XAUUSD"}
    # every tick names its feed (the connection_id the record carries)
    assert all(t[6] == "demo-ring" for t in p.ticks)
    # bid < mid < ask — the spread is honest
    for sym, ts, bid, ask, last, vol, _ in p.ticks:
        assert bid is not None and ask is not None
        assert bid < ask
    st = f.status()
    assert st["state"] == "live"
    assert st["kind"] == "demo"
    assert st["ticks"] == 2
    f.stop()
    assert f.status()["state"] == "stopped"


def test_demo_feed_walk_stays_near_its_anchor():
    f = DemoFeed()
    f.start(FakePipeline(), ["EURUSD"])
    base = f.base_price("EURUSD")
    for _ in range(500):
        f.pump()
    mid = f._last_mid["EURUSD"]
    assert base * 0.95 <= mid <= base * 1.05


# -- the WebSocket feed ---------------------------------------------------------

def test_ws_map_defaults_and_overrides():
    m = _parse_map("")
    assert m["symbol"] == "symbol" and m["bid"] == "bid"
    m = _parse_map("s:symbol,b:bid,a:ask,p:last,t:ts_ms")
    assert m["s"] == "symbol" and m["b"] == "bid"
    assert m["p"] == "last" and m["t"] == "ts_ms"


def test_ws_feed_ingests_a_mapped_frame():
    p = FakePipeline()
    f = WsFeed("wss://venue.example/stream", ["EURUSD"],
               map_spec="s:symbol,b:bid,a:ask,t:ts_ms")
    f.start(p, ["EURUSD"])
    f._on_frame('{"s": "EURUSD", "b": 1.1, "a": 1.1002, "t": 1700000000000}')
    assert len(p.ticks) == 1
    sym, ts, bid, ask, last, vol, conn = p.ticks[0]
    assert (sym, bid, ask, ts, conn) == ("EURUSD", 1.1, 1.1002,
                                         1700000000000, "venue-ws")
    assert f.status()["state"] == "live"


def test_ws_feed_skips_unnameable_frames():
    p = FakePipeline()
    f = WsFeed("wss://venue.example/stream", ["EURUSD"])
    f.start(p, ["EURUSD"])
    f._on_frame("not json at all")
    f._on_frame('{"what": "ever"}')            # no symbol, no price
    f._on_frame('{"symbol": "EURUSD"}')        # a name with no price
    assert p.ticks == []
    assert f.status()["note"].endswith("frames skipped (unmappable)")
    assert f.status()["state"] == "degraded"   # running, nothing arrived


def test_ws_feed_subscribe_message():
    f = WsFeed("wss://x", ["EURUSD", "GBPUSD"])
    msg = f._subscribe_message()
    assert "EURUSD" in msg and "GBPUSD" in msg
    custom = WsFeed("wss://x", ["EURUSD"],
                    subscribe_frame='{"op":"sub","ch":{symbols}}')
    assert custom._subscribe_message() == '{"op":"sub","ch":["EURUSD"]}'


# -- the registry ----------------------------------------------------------------

def test_registry_starts_the_demo_feed_and_reports_status():
    p = FakePipeline()
    r = FeedRegistry()
    r.start(p, ["EURUSD"], ["demo"])
    assert list(r.feeds) == ["demo"]
    statuses = {s["name"]: s for s in r.status()}
    assert statuses["demo-ring"]["kind"] == "demo"
    r.stop()
    assert all(s["state"] == "stopped" for s in r.status())


def test_registry_ws_unconfigured_reports_itself():
    """A named-but-unconfigured feed still appears — the terminal shows
    what isn't wired, never silence."""
    import os
    os.environ.pop("FEED_WS_URL", None)
    r = FeedRegistry()
    r.start(FakePipeline(), [], ["ws"])
    st = r.status()[0]
    assert st["state"] == "stopped"
    assert "FEED_WS_URL" in st["note"]


def test_registry_demo_pump_thread_emits_over_time():
    """The pump thread runs on its own cadence — ticks appear without any
    caller doing anything."""
    p = FakePipeline()
    r = FeedRegistry()
    r.start(p, ["EURUSD"], ["demo"])
    deadline = time.time() + 5
    while not p.ticks and time.time() < deadline:
        time.sleep(0.05)
    r.stop()
    assert p.ticks, "the demo pump never emitted a tick"
    assert p.ticks[0][6] == "demo-ring"
