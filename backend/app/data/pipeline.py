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

import contextlib
import logging
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import session_scope
from ..core.hotstore import HotStore
from ..models.identity import utcnow
from ..models.market import Bar, BarCatalog, Instrument, QuarantinedTick
from .archive import ParquetArchive
from .grammar import make_tick
from .quality import QualityGate, Verdict
from .registry import InstrumentRegistry
from .rollup import TIMEFRAMES, ClosedBar, rollup_tick


logger = logging.getLogger(__name__)


class IngestionPipeline:
    """One path from every venue's wire to the ring, the bars and the archive.

    `db` is either a `Session` (tests own it) or a session **factory**
    (`SessionLocal`, what the app passes). With a factory, every ingest opens
    its own short-lived session under a lock: the feed pump runs on its own
    thread, the bridge feed runs on the event loop, and a SQLAlchemy `Session`
    shared across threads is exactly how the record ends up in
    `PendingRollbackError` after one bad tick. A single writer at a time plus a
    session per unit of work is the cheap, honest fix.
    """

    def __init__(self, db: Session | Callable[[], Session], hot: HotStore,
                 archive_root: Path | str,
                 timeframes: dict[str, int] | None = None,
                 on_tick: Callable[[str, float], None] | None = None) -> None:
        self._factory: Callable[[], Session] | None = db if callable(db) else None
        self._session: Session | None = None if callable(db) else db
        self._lock = threading.RLock()
        self.hot = hot
        self.archive = ParquetArchive(archive_root)
        self.gate = QualityGate()
        self.timeframes = timeframes or dict(TIMEFRAMES)
        self.on_tick = on_tick          # the paper book's resting-order hook
        self._instruments: dict[str, Instrument] = {}
        self._registry_stub = None

    # -- the unit of work ----------------------------------------------------

    @property
    def db(self) -> Session:
        session = self._session
        if session is None:
            raise RuntimeError("ingestion pipeline used outside a unit of work")
        return session

    @property
    def registry(self) -> InstrumentRegistry:
        """Built per unit of work — an `InstrumentRegistry` holds a session."""
        if self._registry_stub is None:
            self._registry_stub = _RegistryProxy(self)
        return self._registry_stub  # type: ignore[return-value]

    @contextlib.contextmanager
    def _uow(self) -> Iterator[Session]:
        with self._lock:
            if self._session is not None:
                # nested: persist_closed called from ingest_raw shares the
                # outer unit of work rather than opening a second transaction
                yield self._session
                return
            if self._factory is None:
                session = self._session
                assert session is not None
                try:
                    yield session
                except Exception:
                    session.rollback()      # a failed tick must not poison the next
                    raise
                return
            with session_scope() as session:
                self._session = session
                try:
                    yield session
                finally:
                    self._session = None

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
        with self._uow():
            return self._ingest_raw(symbol, ts_ms, bid, ask, last, volume, connection_id)

    def _ingest_raw(self, symbol: str, ts_ms: int, bid: float | None,
                    ask: float | None, last: float | None, volume: float,
                    connection_id: str | None) -> Verdict:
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
        # the paper venue's resting book works against the same mid (§52.2)
        if self.on_tick is not None and bid is not None and ask is not None:
            try:
                self.on_tick(symbol, (float(bid) + float(ask)) / 2.0)
            except Exception:                  # a hook failure never loses a tick
                logger.exception("on_tick hook failed for %s", symbol)
        return verdict

    # -- closed bars: one motion, three stores (the §42.5 gate) ----------------

    def persist_closed(self, bars: list[ClosedBar]) -> list[Bar]:
        """The closed bar reaches Postgres (the record), Redis (the bar
        cache), and Parquet (the archive) in this one call. A recomputed
        bar is a REVISION: the record's row gains a revision number and the
        archive upserts by bar_ts — never a silent overwrite (§50.2)."""
        if not bars:
            return []
        with self._uow():
            return self._persist_closed(bars)

    def _persist_closed(self, bars: list[ClosedBar]) -> list[Bar]:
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


class _RegistryProxy:
    """`InstrumentRegistry` bound to the pipeline's current unit of work.

    The original code held one registry (and therefore one session) for the
    process's life, which is the shared-session bug in miniature. This proxy
    builds the registry against whichever session the current tick owns.
    """

    def __init__(self, pipeline: IngestionPipeline) -> None:
        self._pipeline = pipeline

    def __getattr__(self, name: str) -> Any:
        return getattr(InstrumentRegistry(self._pipeline.db), name)
