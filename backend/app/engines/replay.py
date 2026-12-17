"""The bar-replay engine (Plan §54.1, §36.7) — the practice environment.

A session walks the record's bars forward one bar at a time, with the
hide-forward rule enforced SERVER-SIDE (the client never receives a bar
beyond the cursor — the anti-lookahead guarantee is the same engine's
that backtests, and the test probes it like an adversary). Orders placed
against the historical stream rest until the NEXT step reveals a bar:
market orders fill at that bar's open worsened by slippage, limit orders
fill only when the bar trades THROUGH them (never touches — §52.2's
conservatism, applied to practice).

The session's orders live in their own sandboxed paper account, run
through the SAME seven rails (§48), journal with the replay flag set,
and never touch live records or certified stats (§54.1's one-way rule:
replayed bars are read from the record, never written back)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.events import get_bus
from ..engines.backtest import CostModel
from ..engines.relay.relay import Relay, build_intent
from ..models.identity import utcnow
from ..models.journal import JournalEntry
from ..models.market import Bar, Instrument
from ..models.practice import ReplaySession
from ..models.trading import Account, Fill, Order, Position, Venue
from ..runtime import Runtime

logger = logging.getLogger(__name__)

TIMEFRAMES = ("M1", "M5", "M15", "H1", "H4", "D1")


@dataclass
class StepReport:
    cursor: int
    new_bar: dict[str, Any] | None
    fills: list[dict[str, Any]]
    breaching: bool = False


class ReplayEngine:
    """Owns the sessions; every decision input and output lands in the
    tables in the same motion, so a session survives restarts and reopens
    exactly where it left the cursor."""

    def __init__(self, runtime: Runtime | None = None,
                 cost_model: CostModel | None = None) -> None:
        from ..runtime import get_runtime

        self.runtime = runtime or get_runtime()
        self.costs = cost_model or CostModel()

    # -- the bars (§54.1: loaded from the record — Parquet's transactional
    #    copy in the Bar table is the source here; one-way, read-only) -----

    def load_bars(self, db: Session, symbol: str, timeframe: str,
                  start_ts: datetime | None = None, limit: int = 5_000) -> list[dict[str, Any]]:
        instrument = db.scalars(select(Instrument).where(
            Instrument.symbol == symbol, Instrument.delisted.is_(False))).first()
        if instrument is None:
            raise KeyError(f"{symbol} is not in the instrument registry (§50.7)")
        q = (select(Bar).where(Bar.instrument_id == instrument.id,
                               Bar.timeframe == timeframe)
             .order_by(Bar.bar_ts).limit(limit))
        if start_ts is not None:
            q = q.where(Bar.bar_ts >= start_ts)
        return [{"time": int(b.bar_ts.timestamp() * 1000), "open": b.open,
                 "high": b.high, "low": b.low, "close": b.close,
                 "volume": b.volume or 0.0}
                for b in db.scalars(q)]

    # -- session lifecycle ------------------------------------------------------

    def create_session(self, db: Session, user_id: int, symbol: str,
                       timeframe: str, start_ts: datetime | None = None) -> ReplaySession:
        """A fresh session provisions its own sandboxed paper account
        (§54.1: practice trades never touch the live record)."""
        if timeframe not in TIMEFRAMES:
            raise ValueError(f"timeframe must be one of {TIMEFRAMES}")
        bars = self.load_bars(db, symbol, timeframe, start_ts)
        if len(bars) < 5:
            raise ValueError("the record has too few bars for this range — "
                             "the replay engine never synthesizes history (§35.3)")
        venue = db.scalars(select(Venue).where(Venue.slug == "paper")).first()
        account = Account(user_id=user_id, venue_id=venue.id,
                          label=f"replay:{symbol}:{timeframe}", environment="paper",
                          api_enabled=True)
        db.add(account)
        db.flush()
        session = ReplaySession(
            owner_id=user_id, account_id=account.id, symbol=symbol,
            timeframe=timeframe,
            start_ts=datetime.fromtimestamp(bars[0]["time"] / 1000.0, tz=timezone.utc),
            cursor=0, state="paused", speed=1.0, pending=[],
            total_bars=len(bars))
        db.add(session)
        db.commit()
        return session

    # -- the cursor (hide-forward is a property of the server, not a promise) --

    def visible(self, db: Session, session: ReplaySession,
                limit: int = 500) -> dict[str, Any]:
        """Bars[0..cursor] — nothing beyond the cursor ever leaves this
        method, so the client cannot look ahead even if it tries."""
        bars = self.load_bars(db, session.symbol, session.timeframe, session.start_ts)
        revealed = bars[:session.cursor + 1]
        return {"cursor": session.cursor, "total": session.total_bars,
                "state": session.state, "speed": session.speed,
                "bars": revealed[-limit:]}

    def step(self, db: Session, session: ReplaySession, n: int = 1) -> StepReport:
        """Advance the cursor; each revealed bar settles the pending
        orders against itself. The 100 ms-per-step budget (Table 11) is a
        client-rendering budget — the engine's job is to stay far under
        it, which the test asserts."""
        bars = self._bars(db, session)
        fills: list[dict[str, Any]] = []
        advanced = 0
        for _ in range(max(1, n)):
            if session.cursor + 1 >= len(bars):
                break
            session.cursor += 1
            advanced += 1
            bar = bars[session.cursor]
            fills.extend(self._settle_pending(db, session, bar))
        if advanced:
            session.updated_at = utcnow()
            db.commit()
        new_bar = bars[session.cursor] if advanced or session.cursor else None
        return StepReport(cursor=session.cursor, new_bar=new_bar, fills=fills)

    def jump(self, db: Session, session: ReplaySession, ts_ms: int) -> StepReport:
        """Jump-to-date: the cursor moves; the pending orders settle
        against every bar crossed (the historical stream did not pause
        because the trader blinked)."""
        bars = self._bars(db, session)
        target = None
        for i, b in enumerate(bars):
            if b["time"] >= ts_ms:
                target = i
                break
        if target is None:
            raise ValueError("that date is beyond the session's loaded range")
        fills: list[dict[str, Any]] = []
        for idx in range(session.cursor + 1, target + 1):
            fills.extend(self._settle_pending(db, session, bars[idx]))
        session.cursor = target
        session.updated_at = utcnow()
        db.commit()
        return StepReport(cursor=session.cursor, new_bar=bars[target], fills=fills)

    # -- the ticket, against history --------------------------------------------

    def place_order(self, db: Session, session: ReplaySession, *,
                    side: str, type_: str = "market", quantity: float,
                    limit_price: float | None = None) -> dict[str, Any]:
        """Through the SAME rails (§48) — a replay account that breaches
        its daily-loss rail is stopped in practice exactly as it would be
        live. Accepted orders rest until the next step reveals a bar.
        The relay's paper-venue dispatch lands on the replay adapter,
        which accepts and never simulates a live fill at submit time."""
        relay = Relay(db, adapters={"paper": ReplayOrderAdapter()})
        intent = build_intent(
            account_id=session.account_id, instrument=session.symbol, side=side,
            type=type_, quantity=quantity, surface="replay",
            limit_price=limit_price, source_ref=f"replay:{session.id}")
        result = relay.submit(intent)
        if not result.ok:
            rejection = result.rail_rejection
            return {"ok": False, "status": "rejected",
                    "rail": rejection.rail if rejection else "venue",
                    "reason": rejection.reason if rejection else "venue rejected",
                    "remedy": rejection.remedy if rejection else ""}
        order = db.get(Order, result.order_id)
        queue = list(session.pending or [])
        queue.append({"order_id": order.id, "client_order_id": order.client_order_id,
                      "side": side, "type": type_, "quantity": quantity,
                      "limit_price": limit_price})
        session.pending = queue
        db.commit()
        return {"ok": True, "status": "working", "order_id": order.id,
                "client_order_id": order.client_order_id,
                "note": "rests until the next step reveals a bar (the anti-lookahead rule)"}

    # -- internals -----------------------------------------------------------------

    def _bars(self, db: Session, session: ReplaySession) -> list[dict[str, Any]]:
        return self.load_bars(db, session.symbol, session.timeframe, session.start_ts)

    def _settle_pending(self, db: Session, session: ReplaySession,
                        bar: dict[str, Any]) -> list[dict[str, Any]]:
        """Settle every pending order against one newly revealed bar:
        market at the open ± slippage, limit only on trade-through. The
        fill records flow through the relay's own writer, so the journal
        auto-feed, audit chain, and bus all see replay fills exactly as
        they see live ones — flagged, but never second-class."""
        if not session.pending:
            return []
        relay = Relay(db)
        still_pending: list[dict[str, Any]] = []
        fills: list[dict[str, Any]] = []
        slip = self.costs.slippage_ticks * self.costs.tick_size
        for pending in session.pending:
            order = db.get(Order, pending["order_id"])
            fill_price = self._fill_price(pending, bar, slip)
            if fill_price is None or order is None:
                if order is not None:
                    still_pending.append(pending)
                continue
            order.status = "filled"
            db.flush()
            fill = relay._record_fill(order, {
                "venue_order_id": f"replay-{session.id}-{order.id}",
                "qty": float(pending["quantity"]), "price": fill_price,
                "fee": float(pending["quantity"]) * self.costs.commission_per_lot,
                "truth_label": "simulated",        # §55.6: practice is simulated, always
            })
            fills.append({"order_id": order.id, "client_order_id": pending["client_order_id"],
                          "price": fill.price, "qty": fill.qty,
                          "truth_label": "simulated"})
        session.pending = still_pending
        if fills:
            db.commit()
            get_bus().publish_sync(f"replay.{session.id}", {
                "event": "replay_fill", "session_id": session.id, "fills": fills})
        return fills

    def _fill_price(self, pending: dict[str, Any], bar: dict[str, Any],
                    slip: float) -> float | None:
        side, otype = pending["side"], pending["type"]
        if otype == "market":
            return bar["open"] + (slip if side == "buy" else -slip)
        if otype == "limit" and pending.get("limit_price"):
            limit = float(pending["limit_price"])
            # trade-through, not touch (§52.2): the conservative default
            if side == "buy" and bar["low"] < limit:
                return limit
            if side == "sell" and bar["high"] > limit:
                return limit
        return None

    # -- the honest read-back ---------------------------------------------------------

    def journal(self, db: Session, session: ReplaySession) -> list[dict[str, Any]]:
        """The session's practice journal — every entry flagged replay,
        reviewable without ever being confusable with performance."""
        rows = db.scalars(select(JournalEntry).where(
            JournalEntry.account_id == session.account_id)
            .order_by(JournalEntry.id)).all()
        return [{"instrument": e.instrument, "side": e.side, "qty": e.qty,
                 "entry_price": e.entry_price, "replay": e.replay,
                 "ts": e.ts.isoformat()} for e in rows]


class ReplayOrderAdapter:
    """The replay 'venue': accepts the order (it rests until the stream
    advances) and never simulates a live fill at submission time."""

    venue_slug = "replay"

    def place_order(self, intent):  # pragma: no cover - the trivial path
        return {"ok": True, "status": "working",
                "venue_order_id": None, "truth_label": "simulated"}
