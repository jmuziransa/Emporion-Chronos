"""Market-data domain (§19's "Bars and market data" group): the instrument
registry (§50.7) — one registry, every consumer, no private instrument
lists — the closed bars (§50.2), the bar catalog's covered ranges (§28.2),
and quality states (§50.5) stored alongside the trading state."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class Instrument(Base):
    """§50.7: the registry's read model — venue-instrument pairs with metadata,
    platform-canonical names, and the quality state every surface consumes.
    Exit: delisted, never deleted (the journal's history references it)."""

    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("venue_id", "native_symbol"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"), index=True)
    native_symbol: Mapped[str] = mapped_column(String(32))      # EURUSD.x, EUR/USD...
    symbol: Mapped[str] = mapped_column(String(32), index=True)  # platform-canonical
    kind: Mapped[str] = mapped_column(String(16), default="forex")  # forex | crypto | cfd | equity | index
    units_per_lot: Mapped[float] = mapped_column(Float, default=100_000.0)
    lot_step: Mapped[float] = mapped_column(Float, default=0.01)
    min_volume: Mapped[float] = mapped_column(Float, default=0.01)
    max_volume: Mapped[float] = mapped_column(Float, default=100.0)
    price_precision: Mapped[int] = mapped_column(Integer, default=5)
    session: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {"timezone": "UTC", "days": "mon-fri",
                         "open": "00:00", "close": "23:59", "holidays": []},
    )
    quality_state: Mapped[str] = mapped_column(String(16), default="healthy")
    # healthy | degraded | quarantined | halted (§50.5)
    quality_reason: Mapped[str | None] = mapped_column(String(255))
    delisted: Mapped[bool] = mapped_column(Boolean, default=False)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Bar(Base):
    """A closed bar — the record's transactional copy (§28.2 note: the
    operational bars path is Redis-first with Parquet the archive; these rows
    exist for the record's needs — reconciliation, journal P&L). Append-only:
    a recomputation is a revision event, never a silent overwrite (§50.2)."""

    __tablename__ = "bars"
    __table_args__ = (
        UniqueConstraint("instrument_id", "timeframe", "bar_ts"),
        Index("ix_bars_lookup", "instrument_id", "timeframe", "bar_ts"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    timeframe: Mapped[str] = mapped_column(String(4))  # M1 M5 M15 H1 H4 D1
    bar_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float, default=0.0)
    # §27.3 provenance chain: which connection formed it, how, revision state
    source_connection_id: Mapped[str | None] = mapped_column(String(64))
    formation: Mapped[str] = mapped_column(String(16), default="live")  # live | backfilled
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BarCatalog(Base):
    """§28.2: per-symbol covered ranges and resolutions — what makes §27.2's
    coverage honesty possible (the deploy form says what history exists)."""

    __tablename__ = "bar_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    timeframe: Mapped[str] = mapped_column(String(4))
    first_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bar_count: Mapped[int] = mapped_column(Integer, default=0)
    parquet_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class QuarantinedTick(Base):
    """§50.1: a tick that fails the gate is quarantined with its reason —
    never dropped. Written with the evidence for the quality console."""

    __tablename__ = "quarantined_ticks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reason: Mapped[str] = mapped_column(String(48))  # outlier-size | outlier-price | out-of-order | stale
    tick: Mapped[dict] = mapped_column(JSON)
    connection_id: Mapped[str | None] = mapped_column(String(64))
