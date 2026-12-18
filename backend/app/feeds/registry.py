"""The feed registry — which feeds run, and their honest status.

The registry is wired by the FastAPI lifespan: FEEDS (comma list,
default `demo`) names the feeds; the demo feed pumps on its own thread
(one tick per symbol per second), the bridge feed rides the bus, and a
venue WebSocket feed is configured by the FEED_WS_* variables.

    FEEDS=demo            the synthetic ring (paper-first, §35.1)
    FEEDS=demo,mt5-bridge demo plus live MT5 ticks when a terminal attaches
    FEEDS=ws              only the venue socket
    FEEDS=demo,mt5-bridge,ws   everything; each status stands alone

The pipeline is the single injection point: every feed calls
`ingest_raw`, the gate decides, and `/api/market/feeds` reports each
feed's own account of itself — live, degraded, or error, with its note.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

from .demo import DemoFeed
from .mt5 import MT5BridgeFeed
from .ws import WsFeed

_registry: "FeedRegistry | None" = None


class FeedRegistry:
    def __init__(self) -> None:
        self.feeds: dict[str, Any] = {}
        self._pump_thread: threading.Thread | None = None
        self._stop = threading.Event()

    # -- lifecycle -----------------------------------------------------------

    def start(self, pipeline: Any, symbols: list[str], names: list[str]) -> None:
        import os

        for name in names:
            key = name.strip()
            if not key or key in self.feeds:
                continue
            if key == "demo":
                feed = DemoFeed()
                feed.start(pipeline, symbols)
                self.feeds[key] = feed
                self._start_pump(feed)
            elif key == "mt5-bridge":
                feed = MT5BridgeFeed()
                feed.symbols = list(symbols)
                feed.start(pipeline, symbols)
                self.feeds[key] = feed
            elif key == "ws":
                url = os.environ.get("FEED_WS_URL", "")
                if not url:
                    # an unconfigured feed still reports itself — the
                    # terminal shows what IS and what ISN'T wired
                    class _Unconfigured:
                        name, kind = "venue-ws", "ws"
                        def start(self, *a: Any) -> None: ...   # pragma: no cover
                        def stop(self) -> None: ...             # pragma: no cover
                        def status(self) -> dict[str, Any]:
                            return {"name": self.name, "kind": self.kind,
                                    "state": "stopped",
                                    "symbols": [], "ticks": 0,
                                    "last_tick_ms": None,
                                    "note": ("not configured — set FEED_WS_URL, "
                                             "FEED_WS_TOKEN, FEED_WS_SYMBOLS, "
                                             "FEED_WS_SUBSCRIBE, FEED_WS_MAP "
                                             "(see docs/feeds.md)")}
                    self.feeds[key] = _Unconfigured()
                else:
                    symbols_ws = [s for s in (
                        os.environ.get("FEED_WS_SYMBOLS", "").split(",")) if s] or symbols
                    feed = WsFeed(
                        url, symbols_ws,
                        token=os.environ.get("FEED_WS_TOKEN") or None,
                        subscribe_frame=os.environ.get("FEED_WS_SUBSCRIBE") or None,
                        map_spec=os.environ.get("FEED_WS_MAP") or None)
                    feed.start(pipeline, symbols_ws)
                    self.feeds[key] = feed

    def _start_pump(self, demo: DemoFeed) -> None:
        """The demo cadence — a daemon thread, one pump per second."""

        def loop() -> None:
            while not self._stop.is_set() and demo._running:
                try:
                    demo.pump()
                except Exception:
                    pass  # the next second retries; status stays honest
                time.sleep(demo.interval_s)

        self._pump_thread = threading.Thread(target=loop, daemon=True,
                                             name="feed-demo-pump")
        self._pump_thread.start()

    def stop(self) -> None:
        self._stop.set()
        for feed in self.feeds.values():
            try:
                feed.stop()
            except Exception:
                pass

    # -- status ---------------------------------------------------------------

    def status(self) -> list[dict[str, Any]]:
        return [feed.status() for feed in self.feeds.values()]


def get_feed_registry() -> FeedRegistry:
    global _registry
    if _registry is None:
        _registry = FeedRegistry()
    return _registry


def start_feeds(pipeline: Any, symbols: list[str]) -> FeedRegistry:
    """The lifespan hook: FEEDS decides which feeds run (default: demo)."""
    import os

    names = [n for n in os.environ.get("FEEDS", "demo").split(",") if n.strip()]
    registry = get_feed_registry()
    registry.start(pipeline, symbols, names)
    return registry


def feed_status() -> list[dict[str, Any]]:
    return get_feed_registry().status()
