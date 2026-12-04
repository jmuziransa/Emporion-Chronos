"""TWAP (Time-Weighted Average Price) slicing — minimise market impact/slippage.

A large intent is split into N child slices spread evenly over a time window.
Each slice is a plain market order with its own idempotent client_order_id,
so retries can never double-send.  Pure planning logic (no I/O) — the
execution engine drives the actual sends.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TwapSlice:
    index: int
    volume: float
    due_at: float            # epoch seconds
    status: str = "pending"  # pending | filled | failed | skipped
    order_id: str | None = None
    detail: str = ""


def plan_slices(total_volume: float, slices: int, window_sec: float,
                start_at: float) -> list[TwapSlice]:
    """Evenly split total_volume into `slices` slices across window_sec.

    Volumes are rounded to 0.01; rounding dust is pushed onto the last slice
    so the sum always equals the requested total.
    """
    n = max(1, min(int(slices), 50))
    window = max(0.0, float(window_sec))
    per = round(round(total_volume / n, 2), 2)
    out: list[TwapSlice] = []
    assigned = 0.0
    for i in range(n):
        vol = per
        if i == n - 1:
            vol = round(total_volume - assigned, 2)   # dust -> last slice
        due = start_at + (window * i / n if n > 1 else 0.0)
        out.append(TwapSlice(index=i, volume=vol, due_at=round(due, 3)))
        assigned += vol
    return out


def next_due(pending: list[TwapSlice], now_ts: float) -> TwapSlice | None:
    """The slice to send right now (oldest due slice), or None."""
    due = [s for s in pending if s.status == "pending" and s.due_at <= now_ts]
    if not due:
        return None
    return min(due, key=lambda s: s.index)


def is_complete(slices: list[TwapSlice]) -> bool:
    return all(s.status in ("filled", "failed", "skipped") for s in slices)
