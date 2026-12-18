"""The QuoteFeed contract: one streaming source of ticks.

A feed is small on purpose — connect, subscribe, and hand ticks to the
pipeline. Everything else (gating, rings, bars, persistence) is the
data plane's job. `state` is honest: `live`, `stopped`, `degraded`
(connected but nothing arriving), or `error` with the reason.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

STATES = ("live", "stopped", "degraded", "error")


@runtime_checkable
class QuoteFeed(Protocol):
    """Any streaming source of ticks — demo ring, MT5 bridge, venue WS."""

    name: str
    kind: str          # demo | mt5-bridge | ws
    symbols: list[str]

    def start(self, pipeline: Any, symbols: list[str]) -> None:
        """Begin streaming into the pipeline (idempotent)."""
        ...

    def stop(self) -> None:
        """Stop streaming (idempotent). State becomes `stopped`."""
        ...

    def status(self) -> dict[str, Any]:
        """The honest state — name, kind, state, symbols, ticks, last tick,
        and a note the terminal renders verbatim."""
        ...
