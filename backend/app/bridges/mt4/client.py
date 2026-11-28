"""Chronos Bridge client for MetaTrader 4 terminals.

``ChronosMT4Client`` talks to a real MetaTrader 4 terminal through the
Chronos Bridge exactly like the MT5 client (enqueue -> /poll -> /ack ->
/events snapshot), with the MT4 nuances documented below.

Platform id: ``chrono_mt4`` — display label: ``MetaTrader 4``.

MT4 nuances (vs MT5):
  * **Netting-style position tracking**: the bridge treats MT4 as one netted
    position per symbol (the classic MT4 account-statement view).  Positions
    are identified by ticket; on hedging-enabled MT4 brokers multiple tickets
    per symbol can exist — the bridge mirrors each ticket individually, but
    sizing / copy logic should assume netted semantics per symbol.
  * **Volume is expressed in lots** (no volume-step normalisation here — the
    EA rounds to the symbol's lot step on the terminal side).
  * Partial close is ``OrderClose`` with a reduced lots parameter; the wire
    command is identical to MT5 (CLOSE_PARTIAL + close_volume).
"""
from __future__ import annotations

from collections import deque

from ...brokers.base import PlaceOrderResult
from ..mt5.client import _ChronosClientBase

# module-level dedup ring for MT4 (kept separate from the MT5 ring):
# last 512 client_order_ids -> request_id
_MT4_COID_RING: deque[tuple[str, str]] = deque(maxlen=512)
_MT4_COID_SEEN: dict[str, str] = {}


def _mt4_coid_remember(coid: str, request_id: str) -> None:
    """Record a client_order_id in the MT4 ring (evicting the oldest)."""
    if not coid:
        return
    if len(_MT4_COID_RING) == _MT4_COID_RING.maxlen:
        old_coid, _rid = _MT4_COID_RING.popleft()
        _MT4_COID_SEEN.pop(old_coid, None)
    _MT4_COID_RING.append((coid, request_id))
    _MT4_COID_SEEN[coid] = request_id


class ChronosMT4Client(_ChronosClientBase):
    """MetaTrader 4 terminal via the Chronos Bridge (platform id chrono_mt4)."""

    platform = "chrono_mt4"
    display_name = "MetaTrader 4"
    bridge_platform = "mt4"

    # ---- MT4 uses its own dedup ring (separate from MT5 terminals) --------
    def _is_duplicate_coid(self, coid: str) -> str | None:
        return _MT4_COID_SEEN.get(coid)

    def _remember_coid(self, coid: str, request_id: str) -> None:
        _mt4_coid_remember(coid, request_id)

    def _duplicate_result(self, coid: str) -> PlaceOrderResult:
        request_id = _MT4_COID_SEEN.get(coid) or ""
        out = PlaceOrderResult(ok=True, duplicate=True,
                               detail="duplicate client_order_id (MT4 dedup ring)")
        if request_id:
            row = self.backend.get_command(request_id)
            if row:
                prior = self._result_of(row)
                out.order_ticket = prior.order_ticket
                out.position_ticket = prior.position_ticket
                out.filled_price = prior.filled_price
                out.filled_volume = prior.filled_volume
                out.detail = f"{out.detail}; prior: {prior.detail}"
        return out
