"""The relay (Plan §18.1, §48) — one rail, no TradingView, no privileged
controllers. Every surface's orders begin as intents; the relay runs the
seven rails in fixed order, dispatches to the named venue's adapter, and
journals every step to the hash-chained audit chain. Fills are written to
Postgres as they happen — append-only — and the journal's ingestion picks
them up in the same motion (§17.1: auto-feed within 5 seconds of a fill).

Concurrency (§45.14): the relay is the serializer — every intent passes the
rails sequentially per account, so the rails' checks read the account's
state as of the check. The lock is process-wide (`engines.relay.locks`), not
per-instance: a `Relay` is built per request, and a lock nobody else can see
is not a lock. The kill switch survives restarts and a kill-switch-on crash
stays killed (fail-safe, §24.1).

Journal accounting (§17.1): one `journal_entries` row per open position
lifecycle, not one per fill. An add updates the row's average entry price; an
exit writes `exit_price`, realized `pnl` and (when the order carried a stop)
`r_multiple`; the account's balance and equity move by the realized amount in
the same transaction. Before this, every fill wrote an entry with `pnl=None`
and nothing ever closed it — which is why Insights, the tax export, the
portfolio view and the certificates all read zero on a working platform.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, time, timezone
from typing import Any, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.bootstrap import utc_today
from ...core.security import new_client_order_id
from ...models.journal import JournalEntry
from ...models.market import Instrument
from ...models.trading import (Account, EquityAnchor, Fill, KillSwitch, Order,
                               Position, Venue)
from ...models.identity import utcnow
from . import locks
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


@dataclass
class FillAccounting:
    """What one fill did to the book — the journal's inputs."""
    realized_pnl: float = 0.0
    closed_qty: float = 0.0
    opened_qty: float = 0.0
    units_per_lot: float = 100_000.0
    avg_before: float | None = None
    position_flat: bool = False
    direction: int = 0            # +1 long, -1 short (the position's direction)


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

    # -- §45.14 rule one: the relay is the serializer (per account) ---------

    def _lock_for(self, account_id: int) -> Any:
        return locks.account_lock(account_id)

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
                     # the day-start anchor is a row, not the live equity
                     # column: a losing day must not reset its own cutoff
                     "day_start_equity": self._day_start_equity(account),
                     "position_qty_instrument": position_qty},
            instrument=intent.instrument, side=intent.side, qty=intent.quantity,
            client_order_id=intent.client_order_id, recent_order_ids=recent_ids,
            open_positions=open_positions, orders_today=orders_today,
            day_realized_pnl=day_pnl,
            session_open=self._session_open(intent.instrument, venue),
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
        try:
            self.db.flush()
        except IntegrityError:
            # the duplicate rail raced another request: the unique index is
            # the last word, and the answer is still the rail's answer, not a 500
            self.db.rollback()
            rejection = RailRejection(
                rail="duplicate",
                reason=f"an identical intent ({intent.client_order_id}) was already submitted",
                remedy="none needed; the first one is live")
            return RelayResult(False, status="rejected",
                               client_order_id=intent.client_order_id,
                               rail_rejection=rejection)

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

    # -- a fill that arrives later (a working order the venue fills on its own)
    def record_external_fill(self, order: Order, fill: Mapping[str, Any]) -> Fill:
        """Journal a fill the platform did not receive inline — a paper
        resting order worked by the tick path, or a venue's asynchronous
        execution report. Idempotent per venue fill id (§28.1)."""
        with self._lock_for(order.account_id):
            existing = self.db.scalars(select(Fill).where(
                Fill.venue_fill_id == fill.get("venue_order_id"))).first()
            if existing is not None:
                return existing
            row = self._record_fill(order, fill)
            self.db.commit()
            return row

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
            venue = self.db.get(Venue, account.venue_id) if account is not None else None
            adapter = None
            if self.adapter_resolver is not None and account is not None:
                adapter = self.adapter_resolver(order.account_id,
                                                venue.slug if venue else "paper")
            elif venue is not None:
                adapter = self.adapters.get(venue.slug)
            if adapter is None:
                return RelayResult(False, order_id=order.id, status="unknown",
                                   client_order_id=order.client_order_id)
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
        get_bus().publish_sync("accounts", {"account_id": account_id, "kind": kind, **payload})

    # -- fills: the record is append-only; the journal auto-feeds (§17.1) ----

    def _record_fill(self, order: Order, fill: Mapping[str, Any]) -> Fill:
        row = Fill(order_id=order.id, venue_fill_id=fill.get("venue_order_id"),
                   qty=float(fill.get("qty", order.quantity)),
                   price=float(fill.get("price", 0.0)), fee=float(fill.get("fee", 0.0)))
        self.db.add(row)
        self.db.flush()
        accounting = self._apply_position(order, row)
        self._journal_auto_feed(order, row, accounting)
        self.audit.append("fill", {
            "client_order_id": order.client_order_id, "price": row.price,
            "qty": row.qty, "order_id": order.id, "fill_id": row.id,
            "realized_pnl": round(accounting.realized_pnl, 6),
            "truth_label": fill.get("truth_label", "inferred"),
        })
        self._publish(order.account_id, "fill", {
            "event": "fill", "order_id": order.id, "fill_id": row.id,
            "instrument": order.instrument, "side": order.side,
            "price": row.price, "qty": row.qty,
            "realized_pnl": round(accounting.realized_pnl, 6),
            "truth_label": fill.get("truth_label", "inferred"),
        })
        return row

    def _journal_auto_feed(self, order: Order, fill: Fill,
                           accounting: FillAccounting) -> None:
        """§17.1: the journal is fed live from our own performance — and it is
        *closed* live too. One row per position lifecycle:

        - the first fill of a lifecycle opens it (entry price, qty, side);
        - an add re-averages the entry price and grows the qty;
        - an exit writes `exit_price`, accumulates realized `pnl`, and — when
          the order carried a protective stop — the R multiple.
        """
        entry = self.db.scalars(
            select(JournalEntry).where(
                JournalEntry.account_id == order.account_id,
                JournalEntry.instrument == order.instrument,
                JournalEntry.exit_price.is_(None))
            .order_by(JournalEntry.id.desc())).first()

        signed = fill.qty if order.side == "buy" else -fill.qty
        if entry is None or accounting.avg_before is None or self._position_was_flat(accounting):
            # a new lifecycle: this fill is the opening one (an exit with no
            # recorded entry is a reconciliation residual — record it closed)
            if accounting.realized_pnl != 0.0 or accounting.closed_qty > 0:
                row = JournalEntry(
                    account_id=order.account_id, source="auto", fill_ids=str(fill.id),
                    instrument=order.instrument,
                    side="sell" if signed > 0 else "buy",
                    qty=accounting.closed_qty or fill.qty,
                    entry_price=float(accounting.avg_before or fill.price),
                    exit_price=fill.price, pnl=round(accounting.realized_pnl, 6),
                    strategy_ref=order.source_ref,
                    replay=(order.surface == "replay"))
                self.db.add(row)
                self.db.flush()
                self._apply_realized(order.account_id, accounting.realized_pnl)
                return
            row = JournalEntry(
                account_id=order.account_id, source="auto", fill_ids=str(fill.id),
                instrument=order.instrument, side=order.side, qty=fill.qty,
                entry_price=fill.price, strategy_ref=order.source_ref,
                replay=(order.surface == "replay"))
            self.db.add(row)
            self.db.flush()
            return

        if (signed > 0) == (accounting.direction > 0):
            # an add: the row re-averages, so its R multiple stays meaningful
            total = abs(entry.qty) + abs(signed)
            entry.entry_price = ((entry.entry_price * abs(entry.qty)) +
                                 (fill.price * abs(signed))) / total if total else fill.price
            entry.qty = total
            entry.side = order.side
            entry.fill_ids = f"{entry.fill_ids},{fill.id}" if entry.fill_ids else str(fill.id)
        else:
            # an exit (full or partial)
            entry.exit_price = float(fill.price)
            entry.pnl = round(float(entry.pnl or 0.0) + accounting.realized_pnl, 6)
            entry.fill_ids = f"{entry.fill_ids},{fill.id}" if entry.fill_ids else str(fill.id)
            if order.stop_price and entry.entry_price and accounting.units_per_lot:
                risk = abs(entry.entry_price - float(order.stop_price)) * abs(entry.qty) \
                    * accounting.units_per_lot
                if risk > 0:
                    entry.r_multiple = round(float(entry.pnl) / risk, 4)
            self._apply_realized(order.account_id, accounting.realized_pnl)
        self.db.flush()

    @staticmethod
    def _position_was_flat(accounting: FillAccounting) -> bool:
        """True when this fill opened on a flat instrument (no prior position)."""
        return accounting.avg_before is None

    def _apply_realized(self, account_id: int, realized: float) -> None:
        """Realized P&L moves the account's balance and equity in the same
        transaction as the fill — otherwise the risk calculator, the rails and
        every panel read a number that never changes."""
        if not realized:
            return
        account = self.db.get(Account, account_id)
        if account is None:
            return
        account.balance = round(float(account.balance or 0.0) + realized, 6)
        account.equity = round(float(account.equity or 0.0) + realized, 6)

    def _apply_position(self, order: Order, fill: Fill) -> FillAccounting:
        """The position bookkeeping, with the accounting the journal needs.

        Two bugs lived here: the average price was only ever set once (a
        second add never re-averaged), and the fill's `qty` was ignored in
        favour of the order's full quantity (harmless only while partial
        fills do not exist).
        """
        units = self._units_per_lot(order.instrument)
        signed = fill.qty if order.side == "buy" else -fill.qty
        position = (self.db.query(Position)
                    .filter(Position.account_id == order.account_id,
                            Position.instrument == order.instrument,
                            Position.status == "open")
                    .one_or_none())
        accounting = FillAccounting(units_per_lot=units)
        if position is None:
            # `opened_at` is the position's birthday: the portfolio view, the
            # journal's holding-time figure and the tax lots all read it, and
            # a NULL there is a trade that never happened as far as they are
            # concerned
            position = Position(account_id=order.account_id, instrument=order.instrument,
                                qty=signed, avg_price=fill.price, status="open",
                                opened_at=utcnow())
            self.db.add(position)
            accounting.opened_qty = abs(signed)
            accounting.direction = 1 if signed > 0 else -1
            self.db.flush()
            return accounting

        accounting.avg_before = float(position.avg_price) if position.avg_price is not None \
            else None
        accounting.direction = 1 if position.qty > 0 else (-1 if position.qty < 0 else 0)
        qty_before = float(position.qty)

        if qty_before == 0:
            position.qty = signed
            position.avg_price = fill.price
            accounting.opened_qty = abs(signed)
            self.db.flush()
            return accounting

        same_direction = (qty_before > 0) == (signed > 0)
        if same_direction:
            total = qty_before + signed
            position.avg_price = ((float(position.avg_price or fill.price) * abs(qty_before)) +
                                  (fill.price * abs(signed))) / abs(total)
            position.qty = total
            accounting.opened_qty = abs(signed)
        else:
            closing = min(abs(signed), abs(qty_before))
            accounting.closed_qty = closing
            accounting.realized_pnl = round(
                (fill.price - float(position.avg_price or fill.price)) * closing * units
                * (1 if qty_before > 0 else -1), 6)
            position.qty = qty_before + signed
            if abs(position.qty) < 1e-12:
                position.qty = 0.0
                position.status = "closed"
                position.closed_at = utcnow()
                accounting.position_flat = True
            elif (position.qty > 0) != (qty_before > 0):
                # the order flipped the position: the remainder opened here
                position.avg_price = fill.price
                accounting.opened_qty = abs(position.qty)
        self.db.flush()
        return accounting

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

    def _day_start_equity(self, account: Account) -> float:
        """§48.2 rail 3's denominator: the day's opening equity, from a row.

        The anchor is written on the first intent of the trading day and never
        rewritten, so a breach stays a breach until the day rolls.
        """
        day = utc_today()
        anchor = self.db.scalars(select(EquityAnchor).where(
            EquityAnchor.account_id == account.id, EquityAnchor.day == day)).first()
        if anchor is None:
            anchor = EquityAnchor(account_id=account.id, day=day,
                                  equity=float(account.equity or 0.0))
            self.db.add(anchor)
            self.db.flush()
        return float(anchor.equity or 0.0)

    def _day_realized_pnl(self, account_id: int) -> float:
        """The account's realized P&L for the trading day, in currency:
        straight off the journal's closed rows, which are written in the same
        transaction as the fills. Reconciliation (§24.2) still refines against
        venue truth on its cycle; this is the rails' own word between cycles."""
        now = datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        rows = self.db.scalars(select(JournalEntry).where(
            JournalEntry.account_id == account_id,
            JournalEntry.pnl.isnot(None),
            JournalEntry.ts >= start)).all()
        return round(sum(float(r.pnl or 0.0) for r in rows), 6)

    def _units_per_lot(self, instrument_symbol: str) -> float:
        row = (self.db.query(Instrument)
               .filter(Instrument.symbol == instrument_symbol).first())
        units = float(row.units_per_lot) if row is not None else 0.0
        return units if units > 0 else 100_000.0

    def _session_open(self, instrument: str, venue: Venue | None = None) -> bool:
        """§48.2 rail 5: the instrument's session, from its registry metadata.

        The paper venue is always open by decision (D50: the platform's demo
        and paper world does not stop for the weekend — a paper account that
        cannot trade on a Saturday cannot be tested on a Saturday). Live
        venues get the real answer: metadata that parses is honoured, and
        metadata that cannot be parsed is treated as open, because the
        registry is the promise — a venue that declares nothing has not
        declared a closure.
        """
        slug = venue.slug if venue is not None else None
        if slug in (None, "paper"):
            return True
        row = (self.db.query(Instrument)
               .filter(Instrument.symbol == instrument,
                       Instrument.delisted.is_(False)).first())
        session = dict(row.session or {}) if row is not None else {}
        if not session:
            return True
        try:
            zone = ZoneInfo(str(session.get("timezone") or "UTC"))
        except (ZoneInfoNotFoundError, ValueError):
            return True
        now = datetime.now(timezone.utc).astimezone(zone)
        days = str(session.get("days") or "mon-fri").lower()
        weekday = now.weekday()          # 0=Monday
        if days == "mon-fri" and weekday >= 5:
            return False
        if days == "mon-sun":
            pass
        elif days not in ("mon-fri", "mon-sun") and days:
            allowed = {d.strip()[:3] for d in days.split(",") if d.strip()}
            if allowed and now.strftime("%a").lower()[:3] not in allowed:
                return False
        holidays = session.get("holidays") or []
        if isinstance(holidays, list) and now.strftime("%Y-%m-%d") in holidays:
            return False
        opens = self._parse_time(session.get("open"))
        closes = self._parse_time(session.get("close"))
        if opens is None or closes is None:
            return True
        current = now.time()
        if opens == closes:
            return True
        if opens < closes:
            return opens <= current < closes
        # a session that crosses midnight (FX: 22:00 -> 22:00 next day)
        return current >= opens or current < closes

    @staticmethod
    def _parse_time(value: Any) -> time | None:
        try:
            hour, _, minute = str(value or "").partition(":")
            return time(int(hour), int(minute or 0))
        except (TypeError, ValueError):
            return None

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
