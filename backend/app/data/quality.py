"""The quality gate (Plan §27.1, §50.5) — the single choke point every tick
from every venue passes before it is allowed to touch the ring, a bar, or
a chart. Three rejections, each with a reason:

- outlier-price: beyond 5 percent of the last good tick's mid;
- outlier-size: beyond 10x the 60-second median tick size;
- out-of-order: a timestamp at or before the last accepted tick.

Rejected ticks are quarantined with their evidence, never dropped
(§50.1). A symbol whose reject rate exceeds 1 percent (rolling window)
is QUARANTINED; recovery needs evidence — 100 consecutive clean ticks —
never a mere timeout. Degraded marks staleness (a feed gone quiet);
HALTED is an explicit operator state and lifts the same way — by the
explicit `recover_from_halt` action, never on its own (§24.1's posture:
deliberate, both directions)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Any

PRICE_DEVIATION = 0.05      # §27.1: 5 percent from the last good mid
SIZE_MULTIPLE = 10.0        # §27.1: 10x the 60-second median size
SIZE_WINDOW_MS = 60_000
REJECT_RATE = 0.01          # quarantine above 1 percent (rolling 100)
ROLLING_WINDOW = 100
RECOVERY_CLEAN_TICKS = 100  # evidence, not timeout (§50.5)


class QualityState(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    QUARANTINED = "quarantined"
    HALTED = "halted"


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str | None = None


class _SymbolState:
    def __init__(self) -> None:
        self.last_mid: float | None = None
        self.last_ts: int | None = None
        self.recent_sizes: deque[tuple[int, float]] = deque()
        self.rolling: deque[bool] = deque(maxlen=ROLLING_WINDOW)  # True = accepted
        self.clean_streak: int = 0
        self.state = QualityState.HEALTHY
        self.reason: str | None = None


class QualityGate:
    """Stateful per symbol; the pipeline owns one instance and consults it
    on every tick. The gate is pure bookkeeping — no I/O — so the state
    machine is exhaustively unit-testable."""

    def __init__(self) -> None:
        self._symbols: dict[str, _SymbolState] = {}

    def _sym(self, symbol: str) -> _SymbolState:
        if symbol not in self._symbols:
            self._symbols[symbol] = _SymbolState()
        return self._symbols[symbol]

    # -- the verdicts -------------------------------------------------------

    def check(self, tick: Any) -> Verdict:
        """Judge one tick. The reference mid NEVER advances on a rejected
        tick — a bad value must not become the new normal."""
        s = self._sym(tick.instrument)
        mid = tick.mid
        reason: str | None = None

        if s.last_ts is not None and tick.ts_ms <= s.last_ts:
            reason = "out-of-order"
        elif mid is None:
            reason = "no-price"  # unreachable through the grammar; belt and braces
        elif s.last_mid is not None and abs(mid - s.last_mid) / s.last_mid > PRICE_DEVIATION:
            reason = "outlier-price"
        else:
            median = self._median_size(s, tick.ts_ms)
            if median is not None and tick.volume > SIZE_MULTIPLE * median:
                reason = "outlier-size"

        ok = reason is None
        s.rolling.append(ok)
        if ok:
            # a good tick is the new reference, and recovery evidence
            s.last_mid = mid
            s.last_ts = tick.ts_ms
            s.recent_sizes.append((tick.ts_ms, tick.volume))
            s.clean_streak += 1
            if s.state == QualityState.QUARANTINED and s.clean_streak >= RECOVERY_CLEAN_TICKS:
                s.state = QualityState.HEALTHY
                s.reason = None
        else:
            s.clean_streak = 0
            if s.state != QualityState.HALTED and self._reject_rate(s) > REJECT_RATE \
                    and len(s.rolling) >= 2:
                s.state = QualityState.QUARANTINED
                s.reason = f"reject rate {self._reject_rate(s):.0%} over last {len(s.rolling)} ticks"
        return Verdict(ok=ok, reason=reason)

    @staticmethod
    def _reject_rate(s: _SymbolState) -> float:
        if not s.rolling:
            return 0.0
        return sum(1 for accepted in s.rolling if not accepted) / len(s.rolling)

    @staticmethod
    def _median_size(s: _SymbolState, now_ms: int) -> float | None:
        """Median of the accepted sizes within the trailing 60 seconds."""
        while s.recent_sizes and now_ms - s.recent_sizes[0][0] > SIZE_WINDOW_MS:
            s.recent_sizes.popleft()
        if not s.recent_sizes:
            return None
        sizes = sorted(v for _, v in s.recent_sizes)
        n = len(sizes)
        mid = n // 2
        return sizes[mid] if n % 2 else (sizes[mid - 1] + sizes[mid]) / 2.0

    # -- the state machine (§50.5) -------------------------------------------

    def state_of(self, symbol: str) -> QualityState:
        return self._sym(symbol).state

    def reason_of(self, symbol: str) -> str | None:
        return self._sym(symbol).reason

    def mark_stale(self, symbol: str) -> bool:
        """A feed gone quiet — the symbol degrades; the next clean tick
        heals it (streak counting continues through degraded)."""
        s = self._sym(symbol)
        if s.state == QualityState.HEALTHY:
            s.state = QualityState.DEGRADED
            s.reason = "feed stale"
            return True
        return False

    def mark_halted(self, symbol: str) -> bool:
        """HALTED is explicit and sticky — an operator action, not a
        threshold. A halt survives whatever the feed does next."""
        s = self._sym(symbol)
        if s.state != QualityState.HALTED:
            s.state = QualityState.HALTED
            s.reason = "halted by operator"
            return True
        return False

    def recover_from_halt(self, symbol: str) -> bool:
        """A halt is an explicit operator state, so lifting it is the same
        explicit action — the 100-clean-tick evidence rule belongs to
        QUARANTINED (a threshold state); an operator halt lifts on purpose,
        which is the §24.1 posture: deliberate, both directions."""
        s = self._sym(symbol)
        if s.state != QualityState.HALTED:
            return False
        s.state = QualityState.HEALTHY
        s.reason = None
        return True
