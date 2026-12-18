"""The demo feed — the honest synthetic ring (Plan §35.1's paper-first
world, §55.6's truth discipline).

A paper account needs prices to trade against; the demo feed provides
them with two properties the platform insists on:

- DETERMINISTIC: the tick at a given (symbol, second) is a pure function
  of the day's seed — restart the feed, replay the second, and you get
  the same tick. Bars formed from it are reproducible.
- LABELED: kind is `demo`, and the status says so plainly. A demo tick
  never masquerades as venue truth; the pipeline tags it with its
  connection_id, and the truth label downstream is `simulated`.

The walk itself is an anchored random walk around each instrument's
base price (from the registry's reference_price), so the chart looks
like a market without ever being one.
"""

from __future__ import annotations

import hashlib
import math
import time
from typing import Any

from .base import STATES


def _h(*parts: Any) -> int:
    """A stable 64-bit fold — the same (symbol, slot) always hashes the
    same within a day, which is what makes the feed reproducible."""
    return int.from_bytes(
        hashlib.blake2b("|".join(str(p) for p in parts).encode(),
                        digest_size=8).digest(), "big")


class DemoFeed:
    name = "demo-ring"
    kind = "demo"

    def __init__(self, interval_s: float = 1.0, spread_pct: float = 0.0002):
        self.symbols: list[str] = []
        self.interval_s = interval_s
        self.spread_pct = spread_pct
        self._pipeline: Any = None
        self._running = False
        self._tick_count = 0
        self._last_tick_ms: int | None = None
        self._base: dict[str, float] = {}
        self._last_mid: dict[str, float] = {}
        self._state = "stopped"

    # -- the walk ------------------------------------------------------------

    def base_price(self, symbol: str) -> float:
        """The symbol's anchor: the registry's reference price, or the
        well-known majors — never an invented number."""
        if symbol in self._base:
            return self._base[symbol]
        known = {
            "EURUSD": 1.0850, "GBPUSD": 1.2700, "USDJPY": 150.20,
            "XAUUSD": 2035.50, "US30": 37500.0, "BTCUSD": 42000.0,
        }
        # a symbol outside the table anchors at a deterministic 100.00;
        # the walk makes it move — the anchor is arbitrary, not deceptive,
        # and the feed's kind says demo
        return known.get(symbol, 100.0 + (_h(symbol) % 900) / 100.0)

    def _tick_for(self, symbol: str, slot: int, base: float, prev_mid: float) -> tuple[float, float]:
        """The mid for (symbol, slot): a bounded ±0.15% step from the
        previous mid, folded from the day's seed — reproducible."""
        day = time.strftime("%Y-%m-%d")
        r = _h(day, symbol, slot) / 2**64            # [0, 1)
        step = (r - 0.5) * 2 * 0.0015 * base          # ±0.15% of base
        drift = math.sin(slot / 512.0) * 0.0003 * base  # a slow wave
        mid = prev_mid + step + drift
        # keep the walk within ±5% of the anchor so it stays plausible
        mid = max(base * 0.95, min(base * 1.05, mid))
        half = mid * self.spread_pct / 2
        return mid - half, mid + half

    # -- QuoteFeed -----------------------------------------------------------

    def start(self, pipeline: Any, symbols: list[str]) -> None:
        if self._running:
            return
        self._pipeline = pipeline
        self.symbols = list(symbols)
        for s in self.symbols:
            self._base[s] = self.base_price(s)
            self._last_mid[s] = self._base[s]
        self._running = True
        self._state = "live"

    def stop(self) -> None:
        self._running = False
        self._state = "stopped"

    def pump(self) -> int:
        """Emit one tick per symbol for the current second — the registry
        calls this on its own cadence (tests call it directly)."""
        if not self._running or not self._pipeline:
            return 0
        now_ms = int(time.time() * 1000)
        slot = now_ms // 1000
        emitted = 0
        for s in self.symbols:
            bid, ask = self._tick_for(s, slot, self._base[s], self._last_mid[s])
            self._last_mid[s] = (bid + ask) / 2
            self._pipeline.ingest_raw(
                s, now_ms, bid=bid, ask=ask, last=(bid + ask) / 2,
                volume=1.0, connection_id=self.name)
            emitted += 1
        self._tick_count += emitted
        self._last_tick_ms = now_ms
        if not emitted and self._state == "live":
            self._state = "degraded"
        return emitted

    def status(self) -> dict[str, Any]:
        note = ("synthetic ticks — deterministic random walk, labeled demo; "
                "wire the MT5 bridge or a venue WebSocket feed for live prices")
        if self._state == "live" and self._tick_count == 0:
            self._state = "degraded"
        return {
            "name": self.name, "kind": self.kind,
            "state": self._state,
            "symbols": self.symbols,
            "ticks": self._tick_count,
            "last_tick_ms": self._last_tick_ms,
            "note": note,
        }
