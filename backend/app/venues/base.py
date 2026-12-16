"""The adapter skeleton's module map (Plan §45.11) — the shared structure
every venue adapter is built on:

- transport : owns the venue connection (HTTP session, websocket, TLS stream),
  the heartbeat, reconnect-with-backoff, and the rate telemetry — the only
  module that knows the venue's wire formats exist
- codec     : translates between the venue's message shapes and the platform's
  normalized events, in both directions; pure (no I/O), which is what makes
  it exhaustively unit-testable (§64.2's pyramid bottom)
- capability: fetches, caches, and publishes the venue declaration (§45.2)
- state     : the adapter's own bookkeeping, kept crash-recoverable via
  checkpoints to the platform's store
- fixture   : the record-and-replay harness that wraps the transport for
  tests (§45.6)

The adapter itself is a thin composition of the four modules plus whatever
venue quirks genuinely need bespoke code. The eight surfaces (§44.4):
orders (place/modify/cancel/close), positions, history, the quote stream,
the account stream, instrument metadata, reconciliation, and the capability
declaration."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Mapping

# §45.15's normalized error taxonomy — the relay's rejection vocabulary.
NORMALIZED_ERRORS = (
    "insufficient-margin", "market-closed", "invalid-price", "invalid-size",
    "rate-limited", "auth-expired", "duplicate-rejected", "venue-rule", "unknown",
)


@dataclass
class Capability:
    """§45.2's capability declaration — the machine-readable half of the
    ticket's disable-and-say-why rule. Versioned with the adapter; a
    declaration change is a contract-test change."""

    venue: str
    order_types: list[str] = field(default_factory=lambda: ["market", "limit", "stop"])
    hedging: bool = True          # netting venues set False (§46.5)
    oco: str = "absent"           # native | emulated | absent (§48.10)
    trailing_stops: str = "emulated"   # native | emulated (§48.11)
    partial_close: bool = True
    attached_protections: bool = False
    depth_stream: bool = False    # §35.3: no synthesized DOM — greyed + reason
    trade_tape: bool = False      # §38.5: no synthesized tape
    max_orders_per_day: int = 10_000
    paper_default: bool = True    # §44.2: read-only until attested
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue": self.venue, "order_types": self.order_types,
            "hedging": self.hedging, "oco": self.oco,
            "trailing_stops": self.trailing_stops,
            "partial_close": self.partial_close,
            "attached_protections": self.attached_protections,
            "depth_stream": self.depth_stream, "trade_tape": self.trade_tape,
            "max_orders_per_day": self.max_orders_per_day,
            "paper_default": self.paper_default, "version": self.version,
        }


DEFAULT_CAPABILITY = Capability(venue="paper")


class Transport(ABC):
    """The venue connection's owner — the ONLY module that knows the venue's
    wire formats exist. Production adapters subclass this per transport
    (REST, WebSocket, Protobuf/TLS); tests wrap it with FixtureTransport."""

    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def call(self, method: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        """One request/response round trip to the venue."""


class FixtureTransport(Transport):
    """§45.6's record-and-replay: recorded inbound messages replayed in
    recorded order, with the adapter's outbound messages asserted against
    the recorded expectations."""

    def __init__(self, recorded: list[dict[str, Any]]) -> None:
        self.recorded = list(recorded)
        self.sent: list[dict[str, Any]] = []
        self.calls = 0

    def connect(self) -> None:
        self.calls += 1

    def close(self) -> None:
        pass

    def call(self, method: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        self.calls += 1
        self.sent.append({"method": method, "payload": dict(payload)})
        if not self.recorded:
            return {"ok": False, "error": "fixture exhausted"}
        return self.recorded.pop(0)


class Codec(ABC):
    """Pure translation: the platform's normalized order/event model to the
    venue's request shape, and the venue's responses back — no I/O, so it is
    exhaustively unit-testable."""

    @abstractmethod
    def encode_order(self, intent: Mapping[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def decode_ack(self, response: Mapping[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def map_error(self, venue_code: str) -> str:
        """Map the venue's native reason onto §45.15's taxonomy; the native
        code is preserved in the audit record, unmapped codes surface
        verbatim with an unknown- prefix so the table grows as traffic
        teaches it."""


class CapabilityModule(ABC):
    @abstractmethod
    def declaration(self) -> Capability: ...


class StateModule(ABC):
    """Crash-recoverable bookkeeping — checkpoints to the platform's store
    on every state change, so an adapter process restart resumes rather than
    reconciles from zero (§45.11)."""

    @abstractmethod
    def checkpoint(self) -> dict[str, Any]: ...

    @abstractmethod
    def resume(self, state: dict[str, Any]) -> None: ...


class VenueAdapter(ABC):
    """The eight surfaces (§44.4). The relay calls these after the rails; the
    adapter's job on the way out is translation only, and on the way back it
    is normalization only (§45.4)."""

    venue_slug: str = "abstract"
    capability: Capability = DEFAULT_CAPABILITY

    # -- station 1: credential and connection (§45.1)
    @abstractmethod
    def connect(self, credentials: Mapping[str, Any]) -> dict[str, Any]: ...

    # -- station 2: capability declaration (§45.2)
    def declare(self) -> Capability:
        return self.capability

    # -- station 3: instrument synchronization (§45.3)
    @abstractmethod
    def instruments(self) -> list[dict[str, Any]]: ...

    # -- station 4: the command path (§45.4) — orders, idempotent under
    #    client order ids; §48.3's dispatch
    @abstractmethod
    def place_order(self, intent: Mapping[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def cancel_order(self, venue_order_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def close_position(self, instrument: str) -> dict[str, Any]: ...

    # -- station 5: positions and history (§45.4-§45.5)
    @abstractmethod
    def positions(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def history(self, since_ms: int) -> list[dict[str, Any]]: ...

    # -- station 6: reconciliation (§45.5, §55.1)
    @abstractmethod
    def venue_truth(self) -> dict[str, Any]:
        """The venue's own truth: positions, orders, balances — labeled
        'declared' where the venue states it directly, 'inferred' where the
        adapter reconstructs it from endpoints (§45.5)."""

    # -- the quote + account streams (§45.4) join the same quality gate and
    #    the tick ring as every other venue (wired by the ingestion pipeline)


class RateTelemetry:
    """§44.7: every request bucket is counted per venue and per window; the
    counts are compared against the program's ceilings and the adapter
    sheds load by the explicit order when a ceiling approaches — history
    sync pauses first, live quotes and order placement degrade last."""

    def __init__(self) -> None:
        self._buckets: dict[str, list[float]] = {}

    def record(self, bucket: str) -> None:
        self._buckets.setdefault(bucket, []).append(time.monotonic())

    def count(self, bucket: str, window_s: float = 60.0) -> int:
        now = time.monotonic()
        return sum(1 for t in self._buckets.get(bucket, []) if now - t < window_s)

    def approaching(self, bucket: str, ceiling: int, window_s: float = 60.0) -> bool:
        return self.count(bucket, window_s) >= ceiling * 0.8
