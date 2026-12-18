"""The generic venue WebSocket feed — live quotes from any streaming
market-data socket (Plan §50's extension: Match-Trader, TradeLocker,
cTrader, or a broker's own feed).

One connector, configured entirely by the environment — no venue is
hardcoded, and wiring a new source is a deployment decision, not a
code change (the same discipline as the API's CORS origins):

    FEED_WS_URL          wss://venue.example/market-data/stream
    FEED_WS_TOKEN        the bearer/jwt the venue expects
    FEED_WS_SYMBOLS      EURUSD,GBPUSD,XAUUSD
    FEED_WS_SUBSCRIBE    the venue's subscribe frame, {symbols} expands
                         to the configured list (default: {"action":"subscribe","symbols":[{symbols}]})
    FEED_WS_MAP          how a venue frame becomes a tick — a comma list
                         of frame_field:tick_field, e.g.
                         s:symbol,b:bid,a:ask,p:last,t:ts_ms
                         (defaults: symbol,bid,ask,last,ts_ms,timestamp)

Every frame the map cannot name is counted and skipped — the feed
never invents a price or a symbol. Reconnection backs off to 30s and
says so in the status; the terminal renders the note verbatim.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

DEFAULT_MAP = "symbol:symbol,bid:bid,ask:ask,last:last,ts_ms:ts_ms,timestamp:ts_ms"


def _parse_map(spec: str) -> dict[str, str]:
    """frame_field -> tick_field (the first frame field that carries a
    tick field wins; both directions stay honest)."""
    out: dict[str, str] = {}
    for pair in (spec or DEFAULT_MAP).split(","):
        pair = pair.strip()
        if not pair:
            continue
        if ":" in pair:
            frame_field, tick_field = pair.split(":", 1)
        else:
            frame_field = tick_field = pair
        if tick_field not in ("symbol", "bid", "ask", "last", "ts_ms"):
            continue          # a frame can only name tick fields the grammar has
        out.setdefault(frame_field.strip(), tick_field.strip())
    return out or {"symbol": "symbol", "bid": "bid", "ask": "ask",
                   "last": "last", "ts_ms": "ts_ms"}


class WsFeed:
    name = "venue-ws"
    kind = "ws"

    def __init__(self, url: str, symbols: list[str], token: str | None = None,
                 subscribe_frame: str | None = None, map_spec: str | None = None):
        self.url = url
        self.symbols = list(symbols)
        self._token = token
        self._subscribe_frame = subscribe_frame
        self._map = _parse_map(map_spec or "")
        self._pipeline: Any = None
        self._task: asyncio.Task | None = None
        self._running = False
        self._tick_count = 0
        self._skipped = 0
        self._last_tick_ms: int | None = None
        self._state = "stopped"
        self._note = ""

    # -- QuoteFeed -----------------------------------------------------------

    def start(self, pipeline: Any, symbols: list[str]) -> None:
        self._pipeline = pipeline
        if symbols:
            self.symbols = list(symbols)
        self._running = True
        self._state = "degraded"
        # the stream task needs a loop; the lifespan has one. Started
        # outside one (tests drive _on_frame directly), the feed simply
        # runs unattached — its status says degraded, never live.
        if self._task is None:
            try:
                self._task = asyncio.get_running_loop().create_task(self._run())
            except RuntimeError:
                self._task = None

    def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            self._task = None
        self._state = "stopped"

    async def _run(self) -> None:
        """Connect, subscribe, stream; reconnect with capped backoff."""
        import aiohttp

        backoff = 1.0
        while self._running:
            try:
                headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(self.url, headers=headers,
                                                  heartbeat=20) as ws:
                        await ws.send_str(self._subscribe_message())
                        backoff = 1.0
                        self._note = f"connected to {self.url}"
                        async for msg in ws:
                            if msg.type != aiohttp.WSMsgType.TEXT:
                                continue
                            self._on_frame(msg.data)
                            if not self._running:
                                await ws.close()
                                break
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - surfaced in status
                self._state = "error"
                self._note = f"connect failed ({type(exc).__name__}: {exc}); retrying"
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2)
        self._state = "stopped"

    def _subscribe_message(self) -> str:
        if self._subscribe_frame:
            return self._subscribe_frame.replace("{symbols}",
                                                 json.dumps(self.symbols))
        return json.dumps({"action": "subscribe", "symbols": self.symbols})

    def _on_frame(self, raw: str) -> None:
        """One venue frame -> one tick, through the map. Frames the map
        cannot name are counted and skipped."""
        try:
            frame = json.loads(raw)
        except (ValueError, TypeError):
            self._skipped += 1
            return
        if not isinstance(frame, dict):
            self._skipped += 1
            return
        tick: dict[str, Any] = {}
        for frame_field, tick_field in self._map.items():
            v = frame.get(frame_field)
            if v is not None:
                tick[tick_field] = v
        symbol = str(tick.get("symbol") or "")
        if not symbol or not any(k in tick for k in ("bid", "ask", "last")):
            self._skipped += 1
            return
        ts_ms = tick.get("ts_ms") or int(time.time() * 1000)
        if self._pipeline is not None:
            try:
                self._pipeline.ingest_raw(
                    symbol, int(ts_ms),
                    bid=tick.get("bid"), ask=tick.get("ask"), last=tick.get("last"),
                    volume=float(frame.get("volume") or 0.0),
                    connection_id=self.name)
                self._tick_count += 1
                self._last_tick_ms = int(ts_ms)
                self._state = "live"
            except Exception:
                self._skipped += 1

    def status(self) -> dict[str, Any]:
        if self._running and self._state != "error":
            self._state = "live" if self._tick_count > 0 else "degraded"
        note = self._note or (f"configured for {self.url}" if self.url
                              else "not configured (set FEED_WS_URL)")
        if self._skipped:
            note += f"; {self._skipped} frames skipped (unmappable)"
        return {
            "name": self.name, "kind": self.kind,
            "state": self._state,
            "symbols": self.symbols,
            "ticks": self._tick_count,
            "last_tick_ms": self._last_tick_ms,
            "note": note,
        }
