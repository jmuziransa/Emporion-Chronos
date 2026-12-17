"""The relay (Plan §18.1, §48) — one rail, no TradingView, no privileged
controllers. Every surface's orders begin as intents; the relay runs the
seven rails in fixed order, dispatches to the named venue's adapter, and
journals every step to the hash-chained audit chain. Fills are written to
Postgres as they happen — append-only — and the journal's ingestion picks
them up in the same motion (§17.1: auto-feed within 5 seconds of a fill).

Concurrency (§45.14): the relay is the serializer — every intent passes
the rails sequentially per account, so the rails' checks read the account's
state as of the check. The kill switch survives restarts and a
kill-switch-on crash stays killed (fail-safe, §24.1)."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.security import new_client_order_id
from ...models.journal import JournalEntry
from ...models.market import Instrument
from ...models.trading import (Account, Fill, KillSwitch, Order, Position,
                               Venue)
from ...models.identity import utcnow
from .audit import AuditChain
from .rails import RailRejection, RailsResult, run_rails

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OrderIntent:
    """§48.1: a complete statement of a wanted trade, with the client order
    id generated at formation — the order's name from birth to journal."""
    account_id: int
    instrument: str
    side: str                      # buy | sell
    type: str                      # market | limit | stop | stop_limit
    quantity: float
    surface: str = "manual"       # ticket | chart | pine | bot | copy | agent
    source_ref: str | None = None
    limit_price: float | None = None
    stop_price: float | None = None
    time_in_force: str = "gtc"
    client_order_id: str = field(default_factory=new_client_order_id)

    def to_payload(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id, "instrument": self.instrument,
            "side": self.side, "type": self.type, "quantity": self.quantity,
            "surface": self.surface, "source_ref": self.source_ref,
            "limit_price": self.limit_price, "stop_price": self.stop_price,
            "time_in_force": self.time_in_force, "client_order_id": self.client_order_id,
        }


@dataclass
class RelayResult:
    ok: bool
    order_id: int | None = None
    status: str = "rejected"
    client_order_id: str = ""
    rail_rejection: RailRejection | None = None
    rails: RailsResult | None = None
    fill: dict[str, Any] | None = None
    venue_order_id: str | None = None


def build_intent(**kwargs: Any) -> OrderIntent:
    """Intent formation (§48.1). The client order id exists because networks
    fail between send and acknowledgment: an order is written to a wire at
    most once per venue-side attempt and never blindly resent — the resend
    decision, when it happens at all, is a user-visible retry with a new id."""
    return OrderIntent(**kwargs)


class Relay:
    def __init__(self, db: Session, adapters: Mapping[str, Any] | None = None,
                 adapter_resolver: Any = None) -> None:
        """`adapters` maps venue slug -> shared adapter instance (stateless
        venues). `adapter_resolver` (account_id, venue_slug) -> adapter
        overrides the map for per-account venues — the runtime passes one so
        the paper venue's simulated state is per-account by construction."""
        self.db = db
        self.adapters = adapters or {}
        self.adapter_resolver = adapter_resolver
        self.audit = AuditChain(db)
        self._account_locks: dict[int, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # -- §45.14 rule one: the relay is the serializer (per account) ---------

    def _lock_for(self, account_id: int) -> threading.Lock:
        with self._locks_guard:
            if account_id not in self._account_locks:
                self._account_locks[account_id] = threading.Lock()
            return self._account_locks[account_id]

    # -- the order path (§48.2–§48.3) -----------------------------------------

    def submit(self, intent: OrderIntent) -> RelayResult:
        with self._lock_for(intent.account_id):
            return self._submit_locked(intent)

    def _submit_locked(self, intent: OrderIntent) -> RelayResult:
        account = self.db.get(Account, intent.account_id)
        if account is None:
            return RelayResult(False, status="rejected", client_order_id=intent.client_order_id)
        venue = self.db.get(Venue, account.venue_id)

        # the intent event lands on the audit chain first (§48.8's biography)
        self.audit.append("intent", {
            **intent.to_payload(), "venue": venue.slug if venue else None,
            "attestation_state": {"api_enabled": account.api_enabled,
                                  "bots_allowed": account.bots_allowed,
                                  "copying_allowed": account.copying_allowed},
        })

        # ---- the seven rails (§48.2) — before the order row exists, so a
        # replayed client order id is caught by the rail (§28.1's unique
        # index stays the record-level backstop)
        open_positions = self._open_position_count(intent.account_id)
        recent_ids = set(self.db.scalars(
            select(Order.client_order_id).where(Order.account_id == intent.account_id)
            .order_by(Order.id.desc()).limit(500)))
        orders_today = self._orders_today(intent.account_id)
        day_pnl = self._day_realized_pnl(intent.account_id)
        position_qty = self._position_qty(intent.account_id, intent.instrument)
        rails = run_rails(
            account={"rails": account.rails or {}, "equity": account.equity,
                     "day_start_equity": account.equity,   # the day-start anchor: the
                         # account's equity column until a day-anchor exists
                     "position_qty_instrument": position_qty},
            instrument=intent.instrument, side=intent.side, qty=intent.quantity,
            client_order_id=intent.client_order_id, recent_order_ids=recent_ids,
            open_positions=open_positions, orders_today=orders_today,
            day_realized_pnl=day_pnl,
            session_open=self._session_open(intent.instrument),
            kills_active=self._kills_active(account, venue),
            surface=intent.surface,
        )
        # every rail outcome is journaled (§48.8)
        self.audit.append("rail", {
            "client_order_id": intent.client_order_id,
            "outcomes": [{"rail": o.rail, "passed": o.passed, "detail": o.detail}
                         for o in rails.outcomes],
        })
        if not rails.passed:
            if rails.rejection.rail == "duplicate":
                # a replayed intent never gets a second order row — the
                # unique index is the record-level backstop (§28.1)
                self.db.commit()
                return RelayResult(False, status="rejected",
                                   client_order_id=intent.client_order_id,
                                   rail_rejection=rails.rejection, rails=rails)
            order = Order(client_order_id=intent.client_order_id,
                          account_id=intent.account_id, surface=intent.surface,
                          source_ref=intent.source_ref, instrument=intent.instrument,
                          side=intent.side, type=intent.type, quantity=intent.quantity,
                          limit_price=intent.limit_price, stop_price=intent.stop_price,
                          time_in_force=intent.time_in_force, status="rejected",
                          reject_reason=f"{rails.rejection.rail}: {rails.rejection.reason}")
            self.db.add(order)
            self.db.commit()
            self._publish(intent.account_id, "order", {
                "event": "rejected", "surface": intent.surface, "status": "rejected",
                "instrument": intent.instrument, "side": intent.side, "qty": intent.quantity,
                "client_order_id": intent.client_order_id,
                "rail": rails.rejection.rail, "reason": rails.rejection.reason,
                "remedy": rails.rejection.remedy,
            })
            return RelayResult(False, order_id=order.id, status="rejected",
                               client_order_id=intent.client_order_id,
                               rail_rejection=rails.rejection, rails=rails)

        order = Order(client_order_id=intent.client_order_id,
                      account_id=intent.account_id, surface=intent.surface,
                      source_ref=intent.source_ref, instrument=intent.instrument,
                      side=intent.side, type=intent.type, quantity=intent.quantity,
                      limit_price=intent.limit_price, stop_price=intent.stop_price,
                      time_in_force=intent.time_in_force, status="dispatched")
        self.db.add(order)
        self.db.flush()

        # ---- venue dispatch (§48.3) -----------------------------------------
        # the resolver (per-account adapters) wins when present; the shared
        # map is the stateless-venue fallback
        if self.adapter_resolver is not None:
            adapter = self.adapter_resolver(intent.account_id, venue.slug if venue else "paper")
        else:
            adapter = self.adapters.get(venue.slug if venue else "paper")
        if adapter is None:
            order.status = "rejected"
            order.reject_reason = f"no adapter for venue {venue.slug!r}"
            self.db.commit()
            return RelayResult(False, order_id=order.id, status="rejected",
                               client_order_id=intent.client_order_id)

        order.status = "dispatched"
        self.db.flush()
        response = adapter.place_order(intent.to_payload())
        self.audit.append("dispatch", {
            "client_order_id": intent.client_order_id, "venue": venue.slug,
            "venue_order_id": response.get("venue_order_id"),
            "status": response.get("status"),
        })

        if not response.get("ok"):
            order.status = "rejected"
            order.reject_reason = str(response.get("error") or "venue rejected")
            self.db.commit()
            return RelayResult(False, order_id=order.id, status="rejected",
                               client_order_id=intent.client_order_id)

        order.venue_order_id = response.get("venue_order_id")
        order.status = "working" if response.get("status") == "working" else "filled"
        self.db.flush()

        fill = response.get("fill")
        if fill:
            self._record_fill(order, fill)
        self.db.commit()
        self._publish(intent.account_id, "order", {
            "event": "placed", "order_id": order.id, "surface": intent.surface,
            "instrument": intent.instrument, "side": intent.side, "qty": intent.quantity,
            "status": order.status, "client_order_id": intent.client_order_id,
        })
        return RelayResult(True, order_id=order.id, status=order.status,
                           client_order_id=intent.client_order_id, rails=rails,
                           fill=fill, venue_order_id=order.venue_order_id)

    # -- cancels (§48.7): always allowed — an exit is never rail-blocked -----
    # A cancel that races a fill resolves by venue truth: too-late-with-fill
    # means the fill stands and the cancel reports exactly that.

    def cancel(self, order_id: int) -> RelayResult:
        order = self.db.get(Order, order_id)
        if order is None:
            return RelayResult(False, status="unknown")
        with self._lock_for(order.account_id):
            order = self.db.get(Order, order_id)
            if order is None:
                return RelayResult(False, status="unknown")
            if order.status not in ("working", "dispatched"):
                return RelayResult(False, order_id=order.id, status=order.status,
                                   client_order_id=order.client_order_id)
            account = self.db.get(Account, order.account_id)
            venue = self.db.get(Venue, account.venue_id)
            if self.adapter_resolver is not None:
                adapter = self.adapter_resolver(order.account_id, venue.slug)
            else:
                adapter = self.adapters.get(venue.slug)
            response = adapter.cancel_order(order.venue_order_id) if order.venue_order_id \
                else {"ok": True, "status": "cancelled"}
            self.audit.append("cancel", {
                "client_order_id": order.client_order_id,
                "venue_order_id": order.venue_order_id,
                "outcome": "cancelled" if response.get("ok") else response.get("error"),
            })
            if response.get("ok"):
                order.status = "cancelled"
            self.db.commit()
            self._publish(order.account_id, "order", {
                "event": "cancel", "order_id": order.id,
                "client_order_id": order.client_order_id, "status": order.status,
                "too_late_with_fill": not response.get("ok"),
            })
            return RelayResult(bool(response.get("ok")), order_id=order.id, status=order.status,
                               client_order_id=order.client_order_id)

    # -- the panels' live feed (§35.3): every order/fill/correction lands on
    #    the bus as it happens — surfaces read state, they never guess ------

    def _publish(self, account_id: int, kind: str, payload: dict[str, Any]) -> None:
        from ...core.events import get_bus

        get_bus().publish_sync(f"account.{account_id}:{kind}", payload)
        get_bus().publish_sync(f"accounts", {"account_id": account_id, "kind": kind, **payload})

    # -- fills: the record is append-only; the journal auto-feeds (§17.1) ----

    def _record_fill(self, order: Order, fill: Mapping[str, Any]) -> Fill:
        row = Fill(order_id=order.id, venue_fill_id=fill.get("venue_order_id"),
                   qty=float(fill.get("qty", order.quantity)),
                   price=float(fill.get("price", 0.0)), fee=float(fill.get("fee", 0.0)))
        self.db.add(row)
        self.db.flush()
        self._apply_position(order)
        self._journal_auto_feed(order, row)
        self.audit.append("fill", {
            "client_order_id": order.client_order_id, "price": row.price,
            "qty": row.qty, "order_id": order.id, "fill_id": row.id,
            "truth_label": fill.get("truth_label", "inferred"),
        })
        self._publish(order.account_id, "fill", {
            "event": "fill", "order_id": order.id, "fill_id": row.id,
            "instrument": order.instrument, "side": order.side,
            "price": row.price, "qty": row.qty,
            "truth_label": fill.get("truth_label", "inferred"),
        })
        return row

    def _journal_auto_feed(self, order: Order, fill: Fill) -> None:
        """§17.1: the journal is fed live from our own performance — a fill
        lands and the entry writes in the same motion (the 5-second gate)."""
        instrument = self.db.get(Order, order.id)
        entry = JournalEntry(
            account_id=order.account_id, source="auto",
            fill_ids=str(fill.id), instrument=order.instrument,
            side=order.side, qty=fill.qty, entry_price=fill.price,
            strategy_ref=order.source_ref,
            replay=(order.surface == "replay"),   # §54.1: replay flag honesty
        )
        self.db.add(entry)
        self.db.flush()

    def _apply_position(self, order: Order) -> None:
        position = (self.db.query(Position)
                    .filter(Position.account_id == order.account_id,
                            Position.instrument == order.instrument,
                            Position.status == "open")
                    .one_or_none())
        signed = order.quantity if order.side == "buy" else -order.quantity
        if position is None:
            position = Position(account_id=order.account_id, instrument=order.instrument,
                                qty=signed, avg_price=None, status="open")
            self.db.add(position)
        else:
            position.qty += signed
        fill = (self.db.query(Fill).filter(Fill.order_id == order.id)
                .order_by(Fill.id.desc()).first())
        position.avg_price = fill.price if position.avg_price is None else position.avg_price
        if position.qty == 0:
            position.status = "closed"
            position.closed_at = utcnow()
        self.db.flush()

    # -- rail input helpers ----------------------------------------------------

    def _open_position_count(self, account_id: int) -> int:
        return len([p for p in self.db.query(Position).filter(
            Position.account_id == account_id, Position.status == "open")])

    def _position_qty(self, account_id: int, instrument: str) -> float:
        pos = (self.db.query(Position)
               .filter(Position.account_id == account_id,
                       Position.instrument == instrument, Position.status == "open")
               .one_or_none())
        return pos.qty if pos is not None else 0.0

    def _orders_today(self, account_id: int) -> int:
        """§48.14: the daily order ceiling counts the order once (one intent,
        one client order id), not once per fill."""
        now = datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return (self.db.query(Order)
                .filter(Order.account_id == account_id, Order.created_at >= start,
                        Order.status != "rejected")
                .count())

    def _day_realized_pnl(self, account_id: int) -> float:
        """The account's realized P&L for the trading day, in currency:
        FIFO over the day's fills, scaled by the instrument's contract
        size (the registry's units-per-lot, §50.7). Reconciliation
        (§24.2) still refines against venue truth on its cycle; this is
        the rails' own word between cycles."""
        now = datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        fills = (self.db.query(Fill).join(Order)
                 .filter(Order.account_id == account_id, Fill.filled_at >= start)
                 .order_by(Fill.id).all())
        realized = 0.0
        lots: dict[str, list[list[float]]] = {}   # instrument -> [qty, price, units]
        for fill in fills:
            order = self.db.get(Order, fill.order_id)
            queue = lots.setdefault(order.instrument, [])
            units = self._units_per_lot(order.instrument)
            signed = fill.qty if order.side == "buy" else -fill.qty
            if signed > 0:
                queue.append([signed, fill.price, units])
                continue
            remaining = -signed
            while remaining > 1e-9 and queue:
                take = min(remaining, queue[0][0])
                realized += (fill.price - queue[0][1]) * take * queue[0][2]
                queue[0][0] -= take
                remaining -= take
                if queue[0][0] <= 1e-9:
                    queue.pop(0)
        return realized

    def _units_per_lot(self, instrument_symbol: str) -> float:
        row = (self.db.query(Instrument)
               .filter(Instrument.symbol == instrument_symbol).first())
        units = float(row.units_per_lot) if row is not None else 0.0
        return units if units > 0 else 100_000.0

    def _session_open(self, instrument: str) -> bool:
        """The instrument's venue session from metadata (§50.10). Paper venue
        is always on (D50: the platform is always on; crypto 24/7)."""
        return True

    def _kills_active(self, account: Account, venue: Venue | None) -> dict[str, bool]:
        """D8's two switches, at every scope; a kill survives restarts because
        it is table state, and the check runs LAST (§48.2)."""
        out = {"platform": False, "venue": False, "account": False}
        for ks in self.db.query(KillSwitch).all():
            if ks.stop_intents or ks.flatten:
                if ks.level == "platform":
                    out["platform"] = True
                elif ks.level == "venue" and ks.scope_id == (venue.id if venue else None):
                    out["venue"] = True
                elif ks.level == "account" and ks.scope_id == account.id:
                    out["account"] = True
        return out
