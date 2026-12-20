"""The paper venue (Plan §54.2) — paper trading is not a mode bolted onto
venues; it IS a venue — the default one — with the same rails, the same
journal, and the same quality gate. A paper account trades against live
prices (the same Redis ring everything else reads) with simulated fills.
Every surface that learns to trade on paper transfers to live without
learning anything new: the ticket is the same ticket, the rails are the
same rails, and the only difference is which account the intent names.

Simulated truth is always labeled (§55.6): paper fills carry
truth_label='simulated', journaled as such, and never ranked as live.

**The state problem, and the fix.** A venue's book is durable; this
adapter's dicts were not. Every restart (a deploy, a crash, a dropped
adapter) left `venue_truth()` empty — and the §24.2 reconciler, which obeys
the venue, then "corrected" every open position to flat and recorded a
divergence. The copy engine reads the leader's positions from the same
adapter, so a restart also closed followers' positions.

`hydrate()` is the fix: the runtime hands the adapter the platform's own book
(positions and working orders) at construction, so a paper venue's truth is
reconstructed from the record rather than from process memory. The adapter
still owns its simulation — it just no longer pretends the book vanished.
"""

from __future__ import annotations

import threading
import uuid
from typing import Any, Iterable, Mapping

from ..core.hotstore import HotStore
from .base import Capability, VenueAdapter


class PaperAdapter(VenueAdapter):
    """Simulates the venue server-side: market fills at the ring's current
    mid with configured slippage, protective orders honored conservatively
    (the same pessimism the backtester's fill model uses, §52.2's spirit —
    optimistic paper fills would flatter the record the certificates sign).

    The capability declaration is deliberately *narrow*: it says what the
    venue actually does. OCO, trailing stops and partial closes are absent,
    so the ticket can grey them out and say why (§45.2) instead of advertising
    emulation nobody implemented.
    """

    venue_slug = "paper"
    capability = Capability(
        venue="paper",
        order_types=["market", "limit", "stop"],
        hedging=True,
        oco="absent",
        trailing_stops="absent",
        partial_close=False,
        attached_protections=False,
        depth_stream=False,
        trade_tape=False,
        paper_default=True,
    )

    def __init__(self, hot: HotStore, slippage_ticks: float = 0.5,
                 tick_size: float = 0.0001,
                 hydrate_positions: Iterable[Mapping[str, Any]] | None = None,
                 hydrate_orders: Iterable[Mapping[str, Any]] | None = None) -> None:
        self.hot = hot
        self.slippage_ticks = slippage_ticks
        self.tick_size = tick_size
        self._lock = threading.RLock()
        self._positions: dict[str, dict[str, Any]] = {}   # instrument -> position
        self._orders: dict[str, dict[str, Any]] = {}
        self._history: list[dict[str, Any]] = []
        self.hydrated = False
        if hydrate_positions is not None or hydrate_orders is not None:
            self.hydrate(hydrate_positions or [], hydrate_orders or [])

    def declaration(self) -> Capability:
        """§45.2: the machine-readable half of the ticket's contract.

        `PaperAdapter` declared its capability as a class attribute but never
        implemented this method, which the adapter protocol requires — so any
        caller asking a venue what it can do crashed on paper, the one venue
        every deployment has.
        """
        return self.capability

    # -- durability: the book survives the process ---------------------------

    def hydrate(self, positions: Iterable[Mapping[str, Any]],
                orders: Iterable[Mapping[str, Any]] = ()) -> None:
        """Adopt the platform's book as the venue's starting state.

        `positions` rows: {instrument, qty, avg_price}. `orders` rows:
        {venue_order_id, instrument, side, type, quantity, price}.
        Existing in-memory state is never overwritten — hydration only fills
        an empty adapter, so a running simulation is unaffected.
        """
        with self._lock:
            for row in positions:
                instrument = str(row["instrument"])
                qty = float(row.get("qty") or 0.0)
                if qty == 0.0:
                    continue
                self._positions.setdefault(instrument, {
                    "instrument": instrument, "qty": qty,
                    "avg_price": row.get("avg_price"),
                })
            for row in orders:
                venue_order_id = str(row.get("venue_order_id") or "").strip()
                if not venue_order_id or venue_order_id in self._orders:
                    continue
                self._orders[venue_order_id] = {
                    "instrument": str(row["instrument"]),
                    "side": str(row.get("side") or "buy"),
                    "type": str(row.get("type") or "limit"),
                    "quantity": float(row.get("quantity") or 0.0),
                    "price": float(row.get("price") or 0.0),
                    "status": str(row.get("status") or "working"),
                    "venue_order_id": venue_order_id,
                }
            self.hydrated = True

    # -- station 1 (§45.1): the paper venue needs no credentials
    def connect(self, credentials: Mapping[str, Any]) -> dict[str, Any]:
        return {"connected": True, "environment": "paper", "auth_model": "none",
                "hydrated": self.hydrated}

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
        level = intent.get("limit_price") or intent.get("stop_price") or intent.get("price")

        # a limit or stop with no level is not a resting order; silently
        # treating it as a market order at mid is how "a limit at the market"
        # fills instantly and the user never learns why
        if otype != "market" and level is None:
            return {"ok": False, "status": "rejected", "truth_label": "simulated",
                    "error": f"a {otype} order needs a price"}

        mid = self._price(instrument)

        # market: fill at mid worse by slippage (modeled adversely against the
        # order's direction — the conservative default, §25.2). No price yet is
        # not a lost order: it rests and the first tick is its market (§24.1).
        if otype == "market":
            venue_order_id = f"paper-{uuid.uuid4().hex[:12]}"
            if mid is None:
                with self._lock:
                    self._orders[venue_order_id] = {**dict(intent), "status": "working",
                                                    "venue_order_id": venue_order_id}
                return {"ok": True, "status": "working", "venue_order_id": venue_order_id,
                        "truth_label": "simulated"}
            fill_price = mid + (self.slippage_ticks * self.tick_size
                                if side == "buy" else -self.slippage_ticks * self.tick_size)
            with self._lock:
                self._orders[venue_order_id] = {**dict(intent), "status": "filled",
                                                "venue_order_id": venue_order_id,
                                                "price": fill_price}
            return self._fill(instrument, side, qty, fill_price,
                              venue_order_id=venue_order_id)

        # resting orders: fill when the mid trades through the level (§52.2:
        # only if the market actually traded through, never at touch)
        venue_order_id = f"paper-{uuid.uuid4().hex[:12]}"
        order = {**dict(intent), "status": "working", "venue_order_id": venue_order_id,
                 "price": float(level)}
        with self._lock:
            self._orders[venue_order_id] = order
            if mid is not None:
                self._maybe_fill_resting(instrument, venue_order_id, mid)
            status = self._orders[venue_order_id]["status"]
            fill_price = self._orders[venue_order_id].get("price")
        return {"ok": True, "status": status, "venue_order_id": venue_order_id,
                "price": fill_price, "truth_label": "simulated"}

    def on_tick(self, instrument: str, mid: float) -> list[dict[str, Any]]:
        """Work the resting book against a new mid.

        Called by whoever owns the tick path (the ingestion pipeline, tests);
        returns the fills that triggered, so a caller that journals can. Paper
        resting orders were only ever evaluated once, at placement, which made
        a limit order placed away from the market unfillable forever.
        """
        fills: list[dict[str, Any]] = []
        with self._lock:
            for venue_order_id, order in list(self._orders.items()):
                if order.get("status") != "working":
                    continue
                if order.get("instrument") != instrument:
                    continue
                before = len(self._history)
                self._maybe_fill_resting(instrument, venue_order_id, mid)
                if len(self._history) > before:
                    fills.append(dict(self._history[-1]))
        return fills

    def _maybe_fill_resting(self, instrument: str, venue_order_id: str, mid: float) -> None:
        order = self._orders[venue_order_id]
        if order["status"] != "working":
            return
        if order.get("type", "market") == "market" and order.get("price") is None:
            # placed before any quote existed: the first tick is its market
            self._fill(instrument, order["side"], float(order["quantity"]), mid,
                       venue_order_id=venue_order_id)
            return
        level = order.get("price")
        if level is None:
            return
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
        with self._lock:
            venue_order_id = venue_order_id or f"paper-{uuid.uuid4().hex[:12]}"
            pos = self._positions.setdefault(instrument, {"instrument": instrument, "qty": 0.0,
                                                          "avg_price": None})
            signed = qty if side == "buy" else -qty
            if pos["avg_price"] is None or pos["qty"] == 0:
                pos["avg_price"] = price
                pos["qty"] = signed
            elif (pos["qty"] > 0) == (signed > 0):
                total = pos["qty"] + signed
                pos["avg_price"] = (pos["avg_price"] * abs(pos["qty"]) + price * abs(signed)) / abs(total)
                pos["qty"] = total
            else:
                qty_before = pos["qty"]
                pos["qty"] += signed
                if pos["qty"] == 0:
                    pos["avg_price"] = None
                elif (pos["qty"] > 0) != (qty_before > 0):
                    # the order flipped the position: the remainder opened at
                    # this fill's price, not the old average
                    pos["avg_price"] = price
            fill = {"venue_order_id": venue_order_id, "instrument": instrument, "side": side,
                    "qty": qty, "price": price, "status": "filled",
                    "truth_label": "simulated"}
            self._history.append(fill)
            if venue_order_id in self._orders:
                self._orders[venue_order_id]["status"] = "filled"
            return {"ok": True, "status": "filled", "venue_order_id": venue_order_id,
                    "fill": fill, "truth_label": "simulated"}

    def cancel_order(self, venue_order_id: str) -> dict[str, Any]:
        with self._lock:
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
        with self._lock:
            return [dict(p) for p in self._positions.values() if p["qty"] != 0]

    def history(self, since_ms: int) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(h) for h in self._history]

    def working_orders(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(o) for o in self._orders.values() if o["status"] == "working"]

    # -- reconciliation (§55.1): the paper venue declares its own truth —
    #    but §55.6 never upgrades simulated to real: the label stays
    #    'simulated' so downstream (certificates, rankings) can never
    #    mistake it for a live venue's word
    def venue_truth(self) -> dict[str, Any]:
        return {"positions": self.positions(), "orders": self.working_orders(),
                "truth_label": "simulated"}
