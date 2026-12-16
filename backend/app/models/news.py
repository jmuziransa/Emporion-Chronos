"""News-monitoring domain (§16, §6): the economic calendar, news events,
alert rules, and the alert delivery ledger. The module watches, it does not
trade — strategies and copy groups may subscribe to its outputs as inputs
(news-window filter, sentiment gate), but the module itself holds no order
path (§16.3)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class NewsEvent(Base):
    """Calendar and news events with impact classification. Sources are
    free-first per D45 (GDELT + curated RSS + the calendar vendor when traffic
    justifies); provenance is carried per row (§27.3's discipline)."""

    __tablename__ = "news_events"
    __table_args__ = (Index("ix_newsevents_time", "event_time"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), default="calendar")  # calendar | news | gdelt | rss
    event_type: Mapped[str] = mapped_column(String(64))   # e.g. Non-Farm Payrolls, FOMC Rate Decision
    country: Mapped[str | None] = mapped_column(String(8))             # USD, EUR...
    impact: Mapped[str] = mapped_column(String(8), default="medium")   # low | medium | high
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consensus: Mapped[float | None] = mapped_column(Float)
    prior: Mapped[float | None] = mapped_column(Float)
    actual: Mapped[float | None] = mapped_column(Float)
    symbols: Mapped[list] = mapped_column(JSON, default=list)  # affected symbols (§6.2 suppression windows)
    title: Mapped[str | None] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(64), default="internal")  # provenance
    tone: Mapped[float | None] = mapped_column(Float)  # FinBERT score when classified (§6.3)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertRule(Base):
    """§16.3: per-user alert rules on event type, symbol, sector, entity,
    sentiment thresholds; §51.8 adds price/drawing/Pine sources."""

    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(24))  # calendar | price_cross | drawing | pine | openbook | quality
    match: Mapped[dict] = mapped_column(JSON, default=dict)
    # calendar: {event_types: [...], impacts: ["high"], countries: [...]}
    # price: {instrument, op: "above"|"below"|"cross", level}
    classification: Mapped[str] = mapped_column(String(16), default="warning")  # info | warning | critical
    channels: Mapped[list] = mapped_column(JSON, default=lambda: ["inapp"])
    cooldown_s: Mapped[int] = mapped_column(Integer, default=0)   # §35.8: prevent flapping
    expiry: Mapped[str | None] = mapped_column(String(16))         # gtc | dated
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertDelivery(Base):
    """§57.3's delivery ledger: every delivery attempt recorded — queued,
    sent, delivered, acknowledged — because a user disputing an alert that
    never arrived is answered from the record. The ledger must be able to
    indict the platform (§57.3's design rule)."""

    __tablename__ = "alert_deliveries"
    __table_args__ = (Index("ix_alertdeliveries_user_ts", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("alert_rules.id"))
    subject_kind: Mapped[str] = mapped_column(String(24), default="user")  # user | account | group | symbol | platform
    subject: Mapped[str] = mapped_column(String(120))
    classification: Mapped[str] = mapped_column(String(16))  # info | warning | critical
    message: Mapped[str] = mapped_column(String(2000))
    deep_link: Mapped[str | None] = mapped_column(String(500))  # §26.2: deep link to the raising surface
    state: Mapped[str] = mapped_column(String(24), default="queued")
    # queued | sent | delivered | acknowledged | escalated | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    channels: Mapped[list] = mapped_column(JSON, default=list)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
