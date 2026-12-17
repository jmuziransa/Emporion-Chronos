"""The tick grammar v1 (Plan §50.6) — the platform's normalized tick.

Every venue's quote, whatever its wire shape, becomes exactly this before
anything else touches it: versioned (grammar bumps are explicit contract
changes), two-sided or last-trade (never both mixed), venue offset
recorded, and NOTHING DERIVED STORED — mid is computed, never persisted
as if the venue said it."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

GRAMMAR_VERSION = 1


@dataclass(frozen=True)
class Tick:
    """One normalized tick. `ts_ms` is the venue's timestamp in epoch
    milliseconds; `received_ms` (when present) preserves the ingestion
    offset — the difference is the venue's clock skew, kept for the
    quality console, never silently corrected."""

    instrument: str
    ts_ms: int
    bid: float | None = None
    ask: float | None = None
    last: float | None = None
    volume: float = 0.0
    received_ms: int | None = None
    grammar: int = GRAMMAR_VERSION

    @property
    def mid(self) -> float | None:
        """Two-sided ticks mid at (bid+ask)/2; last-trade ticks use last.
        Derived — computed on read, never stored as venue truth."""
        if self.bid is not None and self.ask is not None:
            return (self.bid + self.ask) / 2.0
        return self.last

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrument": self.instrument, "ts_ms": self.ts_ms,
            "bid": self.bid, "ask": self.ask, "last": self.last,
            "volume": self.volume, "received_ms": self.received_ms,
            "grammar": self.grammar,
        }


def make_tick(instrument: str, ts_ms: int, bid: float | None = None,
              ask: float | None = None, last: float | None = None,
              volume: float = 0.0) -> Tick:
    """Construct a normalized tick, enforcing the grammar's invariants:

    - at least one of bid/ask/last must be present;
    - two-sided venues carry BOTH sides — a lone bid (or lone ask) is a
      malformed message, not a tick to guess the other side of;
    - `ts_ms` is the venue's word, taken as-is (out-of-order and stale are
      the quality gate's verdicts, not the grammar's to rewrite).
    """
    if bid is None and ask is None and last is None:
        raise ValueError("a tick needs at least one of bid/ask/last")
    if (bid is None) != (ask is None):
        raise ValueError("two-sided venues carry both sides — lone bid/ask is malformed")
    return Tick(instrument=instrument, ts_ms=int(ts_ms), bid=bid, ask=ask,
                last=last, volume=float(volume))
