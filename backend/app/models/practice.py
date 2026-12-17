"""The practice layer (Plan §54) — replay sessions, competitions, and
prop-firm-sim challenges.

One rule unifies all three (§54.2, the paper-everywhere rule): they are
paper accounts with rules attached — the same rails, the same journal,
the same honesty, with simulated money. A replay account trades against
historical bars; a competition account is a paper account with a
validated ruleset as its rails; a challenge account is a paper account
with a firm profile's overlay. Practice records are flagged, never
confused with performance (§55.6's discipline, extended to practice)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class ReplaySession(Base):
    """§54.1: one bar-replay session — instrument, range cursor, speed,
    and its own sandboxed paper account. The one-way rule lives in the
    engine: bars are read from the record, never written back."""

    __tablename__ = "replay_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    timeframe: Mapped[str] = mapped_column(String(4))
    start_ts: Mapped[str] = mapped_column(DateTime(timezone=True))
    cursor: Mapped[int] = mapped_column(Integer, default=0)     # bars revealed
    state: Mapped[str] = mapped_column(String(12), default="paused")  # playing | paused
    speed: Mapped[float] = mapped_column(Float, default=1.0)    # bars per second
    pending: Mapped[list] = mapped_column(JSON, default=list)   # working orders' queue state
    total_bars: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Competition(Base):
    """§54.3: a weekly competition — a validated ruleset, an entry window,
    and the frozen standings at close. The rules ARE the entrants' rails;
    a rule the platform cannot enforce is rejected at creation, never
    quietly kept."""

    __tablename__ = "competitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    ruleset: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(12), default="open")  # open | closed
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    entry_cap: Mapped[int] = mapped_column(Integer, default=0)      # 0 = uncapped
    standings: Mapped[list] = mapped_column(JSON, default=list)     # frozen at close
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompetitionEntry(Base):
    """One entrant's membership: the paper account the ruleset rails."""

    __tablename__ = "competition_entries"
    __table_args__ = (Index("ix_compentries_comp", "competition_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FirmProfile(Base):
    """§54.4: the prop-firm rule library — phases, targets, rails,
    consistency — composed by a user or picked from the shipped profiles."""

    __tablename__ = "firm_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    rules: Mapped[dict] = mapped_column(JSON, default=dict)
    shipped: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Challenge(Base):
    """One simulated funded challenge: a paper account with a firm
    profile's overlay, gauges computed from fills, and a verdict."""

    __tablename__ = "challenges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("firm_profiles.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    rules: Mapped[dict] = mapped_column(JSON, default=dict)      # the snapshot at start
    state: Mapped[str] = mapped_column(String(12), default="running")  # running | passed | failed
    verdict_reason: Mapped[str | None] = mapped_column(String(255))
    gauges: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
