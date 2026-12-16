"""Journal and analytics domain (§17.1): the auto-fed journal. Fills are
written by the relay and the bridge as they happen — the journal is a live
view of our own executions across every venue. Tags, mistake categories, and
the weekly auto-review arrive in Phase 3 (§39.3)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class JournalEntry(Base):
    """§19 Table 9: journal_entries (auto rows reference fills; import rows
    for legacy statements; sync rows for external brokers)."""

    __tablename__ = "journal_entries"
    __table_args__ = (Index("ix_journal_account_ts", "account_id", "ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    source: Mapped[str] = mapped_column(String(16), default="auto")  # auto | import | sync
    fill_ids: Mapped[str] = mapped_column(String(255), default="")    # comma-separated fill ids (§19)
    instrument: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(4))
    qty: Mapped[float] = mapped_column(Float)
    entry_price: Mapped[float] = mapped_column(Float)
    exit_price: Mapped[float | None] = mapped_column(Float)
    pnl: Mapped[float | None] = mapped_column(Float)
    r_multiple: Mapped[float | None] = mapped_column(Float)
    mae: Mapped[float | None] = mapped_column(Float)   # max adverse excursion
    mfe: Mapped[float | None] = mapped_column(Float)   # max favorable excursion
    replay: Mapped[bool] = mapped_column(Boolean, default=False)  # §54.1: replay flag, practice honesty
    strategy_ref: Mapped[str | None] = mapped_column(String(64))  # script version / bot / copy group attribution
    tags: Mapped[dict] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(String(2000))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
