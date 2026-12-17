"""The instrument registry (Plan §50.7) — one registry, every consumer, no
private instrument lists. Venue adapters propose (venue, native_symbol,
metadata); the registry validates the shape, canonicalizes the platform
name, and records changes as data-quality events. Instruments are
delisted, never deleted — the journal's history references them."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.market import Instrument


class InstrumentRegistry:
    def __init__(self, db: Session) -> None:
        self.db = db

    def propose(self, venue_id: int, native_symbol: str,
                symbol: str | None = None, **meta) -> tuple[Instrument | None, str | None]:
        """Propose an instrument from a venue adapter. Returns (row, err):

        - shape violations (a proposal without a lot step) reject with the
          reason — the venue must say the lot step, the platform does not
          guess it (§50.7);
        - an unchanged re-proposal is an idempotent no-op (venue adapters
          propose on every connect);
        - a metadata change is recorded as a data-quality event and held
          for confirmation — lot step changes retroactively reprice every
          historical order, so they never apply silently;
        - delisted instruments stay delisted (re-listing is an explicit
          operator action, not a side effect of a proposal).
        """
        lot_step = meta.get("lot_step")
        if not lot_step:
            return None, (f"{native_symbol}: proposal without a lot step — rejected; "
                          "the venue declares the lot step, the platform never guesses it (§50.7)")

        existing = self.db.scalars(select(Instrument).where(
            Instrument.venue_id == venue_id,
            Instrument.native_symbol == native_symbol)).first()

        if existing is not None:
            if existing.delisted:
                return None, (f"{native_symbol} is delisted; re-listing is an explicit "
                              "operator action, not a proposal")
            if abs(existing.lot_step - float(lot_step)) > 1e-12:
                # §50.7: recorded as a data-quality event, held for confirm —
                # a silent lot_step change reprices history
                existing.quality_reason = (
                    f"lot_step change proposed: {existing.lot_step} -> {lot_step} "
                    "(held for confirmation)")
                self.db.flush()
                return None, (f"lot_step change {existing.lot_step} -> {lot_step} on "
                              f"{native_symbol} recorded as a data-quality event and held "
                              "for confirmation")
            return existing, None

        row = Instrument(venue_id=venue_id, native_symbol=native_symbol,
                         symbol=symbol or native_symbol,
                         kind=str(meta.get("kind", "forex")),
                         units_per_lot=float(meta.get("units_per_lot", 100_000.0)),
                         lot_step=float(lot_step),
                         min_volume=float(meta.get("min_volume", 0.01)),
                         max_volume=float(meta.get("max_volume", 100.0)),
                         price_precision=int(meta.get("price_precision", 5)),
                         session=dict(meta.get("session") or {
                             "timezone": "UTC", "days": "mon-fri",
                             "open": "00:00", "close": "23:59", "holidays": []}))
        self.db.add(row)
        self.db.flush()
        return row, None

    def delist(self, instrument_id: int) -> bool:
        """§50.7: delisting is the exit — the row stays forever (the
        journal, the bars, and every historical order reference it)."""
        row = self.db.get(Instrument, instrument_id)
        if row is None or row.delisted:
            return False
        row.delisted = True
        row.quality_reason = "delisted"
        self.db.flush()
        return True

    def by_symbol(self, symbol: str) -> list[Instrument]:
        """Active instruments by platform-canonical name — delisted rows
        are history, not tradables."""
        return list(self.db.scalars(select(Instrument).where(
            Instrument.symbol == symbol, Instrument.delisted.is_(False))))

    def by_venue(self, venue_id: int) -> list[Instrument]:
        return list(self.db.scalars(select(Instrument).where(
            Instrument.venue_id == venue_id, Instrument.delisted.is_(False))))
