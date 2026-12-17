"""The rollup (Plan §50.2) — ticks form bars in the hot store; a bar CLOSES
when a tick from the next window arrives, and the closed bar reaches
Postgres (the record), Redis (the bar cache), and Parquet (the archive)
within one rollup tick (the §42.5 gate).

A recomputed bar is a revision, never a silent overwrite (§50.2): the
record's row gains a revision number and the archive upserts by
(bar_ts), keeping both stores saying the same thing."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

# the timeframes the rollup maintains live (§28.2: more resolve from
# history on demand)
TIMEFRAMES: dict[str, int] = {"M1": 60_000, "M5": 300_000, "H1": 3_600_000}


def bar_start_ms(ts_ms: int, window_ms: int) -> int:
    """The start of the window containing ts_ms (epoch ms, floor-aligned)."""
    window_ms = int(window_ms)
    return (int(ts_ms) // window_ms) * window_ms


def ms_to_dt(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)


@dataclass
class ClosedBar:
    """One closed bar on its way to the three stores."""

    instrument: str
    timeframe: str
    bar_ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    tick_count: int = 0
    source_connection_id: str | None = None
    formation: str = "live"          # live | backfilled (§27.3)
    revision: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "bar_ts": self.bar_ts.isoformat(), "open": self.open, "high": self.high,
            "low": self.low, "close": self.close, "volume": self.volume,
            "tick_count": self.tick_count, "formation": self.formation,
            "revision": self.revision,
        }


def _empty_forming(start_ms: int) -> dict[str, Any]:
    return {"start_ms": start_ms, "open": None, "high": None, "low": None,
            "close": None, "volume": 0.0, "count": 0}


def _merge(forming: dict[str, Any], mid: float, volume: float) -> dict[str, Any]:
    if forming["open"] is None:
        forming.update(open=mid, high=mid, low=mid, close=mid)
    else:
        forming["high"] = max(forming["high"], mid)
        forming["low"] = min(forming["low"], mid)
        forming["close"] = mid
    forming["volume"] += volume
    forming["count"] += 1
    return forming


def rollup_tick(hot: Any, symbol: str, tick: Any,
                timeframes: dict[str, int] = TIMEFRAMES,
                connection_id: str | None = None) -> list[ClosedBar]:
    """Fold one accepted tick into the forming bars; return every bar this
    tick closed. A bar closes only when a tick from the NEXT window arrives
    — a forming bar with no successor tick is forming, not closed (§52.2's
    honesty about the last partial window)."""
    closed: list[ClosedBar] = []
    mid = tick.mid
    if mid is None:  # pragma: no cover - grammar guarantees a price
        return closed
    for tf, window in timeframes.items():
        start = bar_start_ms(tick.ts_ms, window)
        forming = hot.get_forming_bar(symbol, tf)
        if forming is not None and start < forming["start_ms"]:
            # a tick older than the forming window (venue clock rewind, or a
            # late feed replay): merging would corrupt the bar — the earlier
            # window is CLOSED, and a correction to it is a deliberate
            # backfill/revision through persist_closed, never a silent merge
            continue
        if forming is None or start > forming["start_ms"]:
            if forming is not None and forming["count"] > 0:
                closed.append(ClosedBar(
                    instrument=symbol, timeframe=tf,
                    bar_ts=ms_to_dt(forming["start_ms"]),
                    open=forming["open"], high=forming["high"], low=forming["low"],
                    close=forming["close"], volume=forming["volume"],
                    tick_count=forming["count"], source_connection_id=connection_id))
            forming = _merge(_empty_forming(start), mid, tick.volume)
        else:
            forming = _merge(forming, mid, tick.volume)
        hot.set_forming_bar(symbol, tf, forming)
    return closed
