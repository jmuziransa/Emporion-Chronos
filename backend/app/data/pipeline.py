"""The ingestion pipeline (Plan §50) — one path from every venue's wire to
the ring, the bars, and the archive:

    raw tick -> grammar -> quality gate -> (reject: quarantine + reason)
                                     -> (accept: tick ring + forming bars)
                                                  -> closed bars -> Postgres
                                                                    + Redis cache
                                                                    + Parquet + manifest

The Phase 0.5 gate (§42.5) is the pipeline's contract: a closed bar
reaches all three stores within one rollup tick — tested as such, not
hoped for."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.hotstore import HotStore
from ..models.identity import utcnow
from ..models.market import Bar, BarCatalog, Instrument, QuarantinedTick
from .archive import ParquetArchive
from .grammar import make_tick
from .quality import QualityGate, Verdict
from .registry import InstrumentRegistry
from .rollup import TIMEFRAMES, ClosedBar, rollup_tick


class IngestionPipeline:
    def __init__(self, db: Session, hot: HotStore, archive_root: Path | str,
                 timeframes: dict[str, int] | None = None) -> None:
        self.db = db
        self.hot = hot
        self.archive = ParquetArchive(archive_root)
        self.gate = QualityGate()
        self.registry = InstrumentRegistry(db)
        self.timeframes = timeframes or dict(TIMEFRAMES)
        self._instruments: dict[str, Instrument] = {}

    # -- §50.7: the registry is the single source of what exists --------------

    def register_instrument(self, instrument: Instrument) -> Instrument:
        """Adopt a registry row: the pipeline ingests only instruments the
        registry accepted — no private instrument lists."""
        self._instruments[instrument.symbol] = instrument
        return instrument

    def _instrument_id(self, symbol: str) -> int:
        row = self._instruments.get(symbol)
        if row is None:
            row = self.db.scalars(select(Instrument).where(
                Instrument.symbol == symbol, Instrument.delisted.is_(False))).first()
            if row is None:
                raise KeyError(
                    f"{symbol} is not in the instrument registry (§50.7) — the venue "
                    "must propose it before the platform ingests it")
            self._instruments[symbol] = row
        return row.id

    # -- the path every tick takes ----------------------------------------------

    def ingest_raw(self, symbol: str, ts_ms: int, bid: float | None = None,
                   ask: float | None = None, last: float | None = None,
                   volume: float = 0.0, connection_id: str | None = None) -> Verdict:
        """One raw tick in; the gate's verdict out. A rejected tick is
        quarantined WITH ITS EVIDENCE — never dropped (§50.1)."""
        tick = make_tick(symbol, ts_ms, bid=bid, ask=ask, last=last, volume=volume)
        verdict = self.gate.check(tick)
        if not verdict.ok:
            self.db.add(QuarantinedTick(
                instrument_id=self._instrument_id(symbol),
                ts=utcnow(),
                reason=verdict.reason or "unknown",
                tick=tick.to_dict(), connection_id=connection_id))
            self.db.commit()
            return verdict

        self.hot.push_tick(symbol, tick.to_dict())
        closed = rollup_tick(self.hot, symbol, tick, self.timeframes, connection_id)
        if closed:
            self.persist_closed(closed)
        return verdict

    # -- closed bars: one motion, three stores (the §42.5 gate) ----------------

    def persist_closed(self, bars: list[ClosedBar]) -> list[Bar]:
        """The closed bar reaches Postgres (the record), Redis (the bar
        cache), and Parquet (the archive) in this one call. A recomputed
        bar is a REVISION: the record's row gains a revision number and the
        archive upserts by bar_ts — never a silent overwrite (§50.2)."""
        out: list[Bar] = []
        for bar in bars:
            instrument_id = self._instrument_id(bar.instrument)
            existing = self.db.scalars(select(Bar).where(
                Bar.instrument_id == instrument_id,
                Bar.timeframe == bar.timeframe,
                Bar.bar_ts == bar.bar_ts)).first()
            if existing is not None:
                existing.open, existing.high = bar.open, bar.high
                existing.low, existing.close = bar.low, bar.close
                existing.volume = bar.volume
                existing.revision += 1          # the recompute is recorded
                row = existing
            else:
                row = Bar(instrument_id=instrument_id, timeframe=bar.timeframe,
                          bar_ts=bar.bar_ts, open=bar.open, high=bar.high,
                          low=bar.low, close=bar.close, volume=bar.volume,
                          source_connection_id=bar.source_connection_id,
                          formation=bar.formation, revision=0)
                self.db.add(row)
            out.append(row)
            self.db.flush()

            # Redis: the operational bar cache
            self.hot.append_closed_bar(bar.instrument, bar.timeframe, bar.to_dict())
            # Parquet: the archive, with its manifest
            self.archive.write_bars(bar.instrument, bar.timeframe, [bar.to_dict()])

            self._update_catalog(instrument_id, bar.timeframe)
        self.db.commit()
        return out

    def _update_catalog(self, instrument_id: int, timeframe: str) -> None:
        """§28.2: the covered range per symbol — what makes the deploy
        form's coverage claims honest."""
        catalog = self.db.scalars(select(BarCatalog).where(
            BarCatalog.instrument_id == instrument_id,
            BarCatalog.timeframe == timeframe)).first()
        if catalog is None:
            catalog = BarCatalog(instrument_id=instrument_id, timeframe=timeframe)
            self.db.add(catalog)
        bounds = self.db.execute(select(
            func.min(Bar.bar_ts), func.max(Bar.bar_ts), func.count(Bar.id)
        ).where(Bar.instrument_id == instrument_id,
                Bar.timeframe == timeframe)).one()
        catalog.first_ts, catalog.last_ts, catalog.bar_count = bounds
        catalog.parquet_ok = True
        self.db.flush()
