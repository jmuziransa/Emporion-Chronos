"""The paper venue (Plan §54.2) — paper trading is not a mode bolted onto
venues; it IS a venue — the default one — with the same rails, the same
journal, and the same quality gate. A paper account trades against live
prices (the same Redis ring everything else reads) with simulated fills.
Every surface that learns to trade on paper transfers to live without
learning anything new: the ticket is the same ticket, the rails are the
same rails, and the only difference is which account the intent names.

Simulated truth is always labeled (§55.6): paper fills carry
truth_label='simulated', journaled as such, and never ranked as live."""

from __future__ import annotations

import uuid
from typing import Any, Mapping

from ..core.hotstore import HotStore
from .base import Capability, VenueAdapter


class PaperAdapter(VenueAdapter):
    """Simulates the venue server-side: market fills at the ring's current
    mid with configured slippage, protective orders honored conservatively
    (the same pessimism the backtester's fill model uses, §52.2's spirit —
    optimistic paper fills would flatter the record the certificates sign)."""

    venue_slug = "paper"
    capability = Capability(
        venue="paper",
        order_types=["market", "limit", "stop"],
        hedging=True,
        oco="emulated",
        trailing_stops="emulated",
        partial_close=True,
        attached_protections=False,
        depth_stream=False,
        trade_tape=False,
        paper_default=True,
    )

    def __init__(self, hot: HotStore, slippage_ticks: float = 0.5,
                 tick_size: float = 0.0001) -> None:
        self.hot = hot
        self.slippage_ticks = slippage_ticks
        self.tick_size = tick_size
        self._positions: dict[str, dict[str, Any]] = {}   # instrument -> position
        self._orders: dict[str, dict[str, Any]] = {}
        self._history: list[dict[str, Any]] = []

    # -- station 1 (§45.1): the paper venue needs no credentials
    def connect(self, credentials: Mapping[str, Any]) -> dict[str, Any]:
        return {"connected": True, "environment": "paper", "auth_model": "none"}

    # -- station 3 (§45.3): the paper venue's instruments come from the registry
    def instruments(self) -> list[dict[str, Any]]:
        return []

    # -- the command path ------------------------------------------------------

    def _price(self, instrument: str) -> float | None:
        ticks = self.hot.last_ticks(instrument, 1)
        if not ticks:
            return None
        tick = ticks[0]
        if tick.get("bid") is not None and tick.get("ask") is not None:
            return (tick["bid"] + tick["ask"]) / 2.0
        return tick.get("last")

    def place_order(self, intent: Mapping[str, Any]) -> dict[str, Any]:
        instrument = str(intent["instrument"])
        side = str(intent["side"])
        otype = str(intent.get("type", "market"))
        qty = float(intent["quantity"])
        price = self._price(instrument)
        if price is None:
            # §24.1's posture: no price -> no fill; the order sits working
            venue_order_id = f"paper-{uuid.uuid4().hex[:12]}"
            self._orders[venue_order_id] = {**dict(intent), "status": "working",
                                            "venue_order_id": venue_order_id}
            return {"ok": True, "status": "working", "venue_order_id": venue_order_id,
                    "truth_label": "simulated"}

        # market: fill at mid worse by slippage (modeled adversely against
        # the order's direction — the conservative default, §25.2)
        if otype == "market":
            fill_price = price + (self.slippage_ticks * self.tick_size
                                  if side == "buy" else -self.slippage_ticks * self.tick_size)
            venue_order_id = f"paper-{uuid.uuid4().hex[:12]}"
            self._orders[venue_order_id] = {**dict(intent), "status": "filled",
                                            "venue_order_id": venue_order_id,
                                            "price": fill_price}
            return self._fill(instrument, side, qty, fill_price,
                              venue_order_id=venue_order_id)

        # resting orders: fill when the mid trades through the limit (§52.2:
        # only if the market actually traded through, never at touch)
        venue_order_id = f"paper-{uuid.uuid4().hex[:12]}"
        order = {**dict(intent), "status": "working", "venue_order_id": venue_order_id,
                 "price": float(intent.get("limit_price") or intent.get("stop_price") or price)}
        self._orders[venue_order_id] = order
        self._maybe_fill_resting(instrument, venue_order_id, price)
        return {"ok": True, "status": self._orders[venue_order_id]["status"],
                "venue_order_id": venue_order_id, "truth_label": "simulated"}

    def _maybe_fill_resting(self, instrument: str, venue_order_id: str, mid: float) -> None:
        order = self._orders[venue_order_id]
        if order["status"] != "working":
            return
        level = order["price"]
        side = order["side"]
        otype = order.get("type")
        hit = (
            (otype == "limit" and ((side == "buy" and mid < level) or (side == "sell" and mid > level)))
            or (otype in ("stop", "stop_limit") and
                ((side == "buy" and mid >= level) or (side == "sell" and mid <= level)))
        )
        if hit:
            self._fill(instrument, side, float(order["quantity"]), level,
                       venue_order_id=venue_order_id)

    def _fill(self, instrument: str, side: str, qty: float, price: float,
              venue_order_id: str | None = None) -> dict[str, Any]:
        venue_order_id = venue_order_id or f"paper-{uuid.uuid4().hex[:12]}"
        pos = self._positions.setdefault(instrument, {"instrument": instrument, "qty": 0.0,
                                                      "avg_price": None})
        signed = qty if side == "buy" else -qty
        if pos["avg_price"] is None or pos["qty"] == 0:
            pos["avg_price"] = price
            pos["qty"] = signed
        elif (pos["qty"] > 0) == (signed > 0):
            total = pos["qty"] + signed
            pos["avg_price"] = (pos["avg_price"] * pos["qty"] + price * qty) / total
            pos["qty"] = total
        else:
            pos["qty"] += signed
            if pos["qty"] == 0:
                pos["avg_price"] = None
        fill = {"venue_order_id": venue_order_id, "instrument": instrument, "side": side,
                "qty": qty, "price": price, "status": "filled", "truth_label": "simulated"}
        self._history.append(fill)
        if venue_order_id in self._orders:
            self._orders[venue_order_id]["status"] = "filled"
        return {"ok": True, "status": "filled", "venue_order_id": venue_order_id,
                "fill": fill, "truth_label": "simulated"}

    def cancel_order(self, venue_order_id: str) -> dict[str, Any]:
        order = self._orders.get(venue_order_id)
        if order is None:
            return {"ok": False, "error": "unknown order", "normalized": "unknown"}
        if order["status"] == "filled":
            # §48.7: a cancel that races a fill resolves by venue truth —
            # the fill stands, the cancel reports too-late-with-fill
            return {"ok": False, "error": "too-late-with-fill",
                    "normalized": "venue-rule", "truth_label": "simulated"}
        order["status"] = "cancelled"
        return {"ok": True, "status": "cancelled", "truth_label": "simulated"}

    def close_position(self, instrument: str) -> dict[str, Any]:
        pos = self._positions.get(instrument)
        if pos is None or pos["qty"] == 0:
            return {"ok": False, "error": "no position", "normalized": "unknown"}
        price = self._price(instrument)
        if price is None:
            return {"ok": False, "error": "no price", "normalized": "market-closed"}
        qty = abs(pos["qty"])
        side = "sell" if pos["qty"] > 0 else "buy"
        # _fill nets the position to flat (signed opposite qty applied to pos)
        return self._fill(instrument, side, qty, price)

    # -- positions and history ---------------------------------------------------

    def positions(self) -> list[dict[str, Any]]:
        return [dict(p) for p in self._positions.values() if p["qty"] != 0]

    def history(self, since_ms: int) -> list[dict[str, Any]]:
        return [dict(h) for h in self._history]

    # -- reconciliation (§55.1): the paper venue declares its own truth —
    #    but §55.6 never upgrades simulated to real: the label stays
    #    'simulated' so downstream (certificates, rankings) can never
    #    mistake it for a live venue's word
    def venue_truth(self) -> dict[str, Any]:
        return {"positions": self.positions(),
                "orders": [o for o in self._orders.values() if o["status"] == "working"],
                "truth_label": "simulated"}
