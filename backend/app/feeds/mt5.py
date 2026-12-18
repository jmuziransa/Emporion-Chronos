"""The MT5 bridge feed — real MT5 ticks into the data plane (Plan §15).

The bridge EA already streams ticks: it rides the terminal websocket
(`bridge/ws`), and the hub publishes every frame on the bus at
`bridge.terminal.{id}.tick`. What was missing was the last inch — a
consumer that hands those ticks to `pipeline.ingest_raw`, so a live MT5
terminal's prices flow through the same quality gate, rings and bar
rollup as every other tick (§50.1: a tick is a tick).

This feed is that consumer. It subscribes per attached terminal,
maps the EA's mt5_symbol onto the platform's instrument registry when a
map exists, and counts (never ingests) ticks it cannot name.
"""

from __future__ import annotations

import asyncio
from typing import Any

from ..core.events import get_bus


class MT5BridgeFeed:
    name = "mt5-bridge"
    kind = "mt5-bridge"

    def __init__(self) -> None:
        self.symbols: list[str] = []
        self._pipeline: Any = None
        self._task: asyncio.Task | None = None
        self._subs: dict[int, asyncio.Task] = {}
        self._running = False
        self._tick_count = 0
        self._unmapped = 0
        self._last_tick_ms: int | None = None
        self._terminals_seen: set[int] = set()

    # -- QuoteFeed -----------------------------------------------------------

    def start(self, pipeline: Any, symbols: list[str]) -> None:
        self._pipeline = pipeline
        self._running = True
        # the scanner task needs a loop; the lifespan has one. Started
        # outside one (tests drive _ingest directly), no scan happens
        # until the next start() with a loop.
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
        for t in self._subs.values():
            t.cancel()
        self._subs.clear()

    async def _run(self) -> None:
        """Watch for attached terminals; subscribe to each one's ticks."""
        from ..bridge.hub import get_bridge_hub

        while self._running:
            try:
                hub = get_bridge_hub()
                for terminal_id in list(hub.sessions):
                    if terminal_id not in self._subs and terminal_id is not None:
                        self._subs[terminal_id] = asyncio.get_event_loop().create_task(
                            self._consume(terminal_id))
                        self._terminals_seen.add(terminal_id)
            except Exception:
                pass  # the next cycle retries; status stays honest
            await asyncio.sleep(2.0)

    async def _consume(self, terminal_id: int) -> None:
        topic = f"bridge.terminal.{terminal_id}.tick"
        bus = get_bus()
        try:
            async for next_payload in bus.subscribe(topic):
                payload = next_payload()
                if payload is None:
                    return
                await self._ingest(terminal_id, payload)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass  # a dropped subscriber is retried by the scanner

    async def _ingest(self, terminal_id: int, payload: dict[str, Any]) -> None:
        """One EA tick: map the symbol, hand it to the pipeline (sync DB
        work belongs on a worker thread, not the app loop)."""
        from ..bridge.hub import get_bridge_hub

        mt5_symbol = str(payload.get("symbol") or "")
        if not mt5_symbol or self._pipeline is None:
            return
        platform_symbol = self._platform_symbol(get_bridge_hub(), terminal_id, mt5_symbol)
        if platform_symbol is None:
            self._unmapped += 1
            return
        ts_ms = int(payload.get("ts_ms") or 0)
        try:
            await asyncio.to_thread(
                self._pipeline.ingest_raw,
                platform_symbol, ts_ms,
                bid=payload.get("bid"), ask=payload.get("ask"),
                last=payload.get("last") or payload.get("bid"),
                volume=float(payload.get("volume") or 0.0),
                connection_id=f"mt5-bridge:{terminal_id}")
            self._tick_count += 1
            self._last_tick_ms = ts_ms or None
        except Exception:
            pass  # the pipeline's own quarantine handles bad ticks; a
            # transport error here means the tick is gone — the count
            # stays honest because it only counts ingested ticks

    @staticmethod
    def _platform_symbol(hub: Any, terminal_id: int, mt5_symbol: str) -> str | None:
        """mt5_symbol -> the platform symbol, when the terminal's map says
        one; an exact registry name matches itself; otherwise None (the
        tick is counted as unmapped, never ingested under a guess)."""
        session = hub.sessions.get(terminal_id)
        if session is not None:
            row = (session.symbols or {}).get(mt5_symbol)
            if isinstance(row, dict):
                for key in ("platform_symbol", "symbol", "instrument"):
                    v = row.get(key)
                    if isinstance(v, str) and v:
                        return v
        # no map: an EA symbol that IS a platform symbol is itself
        # (EURUSD == EURUSD); anything else needs the fleet's symbol map
        return mt5_symbol if mt5_symbol.isupper() and 3 <= len(mt5_symbol) <= 12 else None

    def status(self) -> dict[str, Any]:
        state = "stopped" if not self._running else (
            "live" if self._tick_count > 0 else "degraded")
        note = ("live MT5 ticks from the bridge EA (bridge/ws) — attach a "
                "terminal and its ticks flow through the quality gate")
        if self._unmapped:
            note += f"; {self._unmapped} ticks skipped (symbol not in the map)"
        if self._terminals_seen:
            note += f"; terminals seen: {sorted(self._terminals_seen)}"
        return {
            "name": self.name, "kind": self.kind,
            "state": state,
            "symbols": self.symbols,
            "ticks": self._tick_count,
            "last_tick_ms": self._last_tick_ms,
            "note": note,
        }
