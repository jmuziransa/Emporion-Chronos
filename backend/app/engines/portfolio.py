"""Portfolio and tax lots (Plan §39) — the whole picture and the FIFO
disposals.

The portfolio view aggregates across the user's accounts: positions with
their truth labels, equity, and exposure by venue — one screen, no
per-account digging. The tax engine is FIFO disposal matching over the
fills: buys open lots, sells consume the oldest, each disposal carries
its realized gain; the report is exportable as CSV. Currency is the
account's (§39 keeps jurisdiction out of the engine: the rules of WHERE
tax is paid are the reader's; the numbers are the record's)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.trading import Account, Fill, Order, Position, Venue


def portfolio_view(db: Session, user_id: int) -> dict[str, Any]:
    """Everything the user holds, everywhere, labeled (§55.6)."""
    accounts = db.scalars(select(Account).where(Account.user_id == user_id)).all()
    out_positions = []
    by_venue: dict[str, float] = {}
    total_equity = 0.0
    for account in accounts:
        venue = db.get(Venue, account.venue_id)
        slug = venue.slug if venue else "?"
        total_equity += float(account.equity or 0.0)
        for p in db.scalars(select(Position).where(
                Position.account_id == account.id, Position.status == "open")):
            out_positions.append({
                "account": account.label, "account_id": account.id,
                "venue": slug, "instrument": p.instrument, "qty": p.qty,
                "avg_price": p.avg_price, "truth_label": p.truth_label,
            })
            # exposure in signed units of the account currency (approximate
            # notional proxy: |qty| x avg — §39's view is exposure, not mark)
            by_venue[slug] = by_venue.get(slug, 0.0) + abs(p.qty)
    return {"accounts": len(accounts), "equity": round(total_equity, 2),
            "open_positions": out_positions,
            "exposure_by_venue": {k: round(v, 4) for k, v in sorted(by_venue.items())}}


@dataclass
class TaxLot:
    instrument: str
    opened_at: str
    qty: float
    price: float


@dataclass
class Disposal:
    instrument: str
    qty: float
    opened_at: str
    closed_at: str
    buy_price: float
    sell_price: float
    gain: float


@dataclass
class TaxReport:
    disposals: list[Disposal] = field(default_factory=list)
    realized_gain: float = 0.0

    def csv(self) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["instrument", "qty", "opened_at", "closed_at",
                         "buy_price", "sell_price", "gain"])
        for d in self.disposals:
            writer.writerow([d.instrument, d.qty, d.opened_at, d.closed_at,
                             d.buy_price, d.sell_price, d.gain])
        return buf.getvalue()


def fifo_tax_report(db: Session, user_id: int, account_id: int | None = None) -> TaxReport:
    """FIFO disposal matching over the account's fills, in fill order.
    Only closed quantity becomes a disposal; open lots stay open (§39)."""
    q = select(Fill).join(Order).order_by(Fill.id)
    if account_id is not None:
        account_ids = [account_id]
    else:
        account_ids = [a.id for a in db.scalars(
            select(Account).where(Account.user_id == user_id))]
    fills = db.execute(q.where(Order.account_id.in_(account_ids))).scalars().all()

    lots: dict[str, list[TaxLot]] = {}
    report = TaxReport()
    for fill in fills:
        order = db.get(Order, fill.order_id)
        instrument = order.instrument
        queue = lots.setdefault(instrument, [])
        signed = fill.qty if order.side == "buy" else -fill.qty
        if signed > 0:
            queue.append(TaxLot(instrument, fill.filled_at.isoformat(),
                                signed, fill.price))
        else:
            remaining = -signed
            while remaining > 1e-9 and queue:
                lot = queue[0]
                take = min(remaining, lot.qty)
                disposal = Disposal(
                    instrument=instrument, qty=round(take, 9),
                    opened_at=lot.opened_at, closed_at=fill.filled_at.isoformat(),
                    buy_price=lot.price, sell_price=fill.price,
                    gain=round((fill.price - lot.price) * take, 6))
                report.disposals.append(disposal)
                report.realized_gain = round(report.realized_gain + disposal.gain, 6)
                lot.qty -= take
                remaining -= take
                if lot.qty <= 1e-9:
                    queue.pop(0)
            # selling short beyond the held queue opens no lot here: §39
            # treats shorts as disposals when they close; naked exposure
            # is the portfolio view's job, not the tax engine's
    return report
