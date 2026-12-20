"""Trading-record domain (Plan §19 Table 9, §28.1 critical tables):
venues, accounts (the copy engine's generalized unit — §46), orders, fills,
positions, relay_events (the audit chain), kill switches.

Every order surface converges here: intents with client order ids, the seven
rails' verdicts, fills as they land (append-only), positions maintained by
reconciliation to venue truth — never trusting the relay's view alone."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class Venue(Base):
    """The venue table (§18.2): every broker/exchange with a usable API, plus
    the paper venue (the default — §54.2) and the MT5 bridge (a venue family)."""

    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(48), unique=True)   # paper | matchtrader | tradelocker | mt5 | binance ...
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(24))                # paper | prop_cfd | mt5 | crypto | equity
    auth_model: Mapped[str] = mapped_column(String(24), default="none")  # none | token | jwt_password | oauth
    paper_default: Mapped[bool] = mapped_column(Boolean, default=False)  # §44.2: read-only until attested
    capability: Mapped[dict] = mapped_column(JSON, default=dict)  # §45.2 declaration (adapters publish)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Account(Base):
    """A connected trading account — the copy engine's unit of membership
    (§46): an MT5 terminal is an account with a terminal transport; a paper
    account is a venue with simulated fills (§54.2).

    Attestations (§44.2): api_enabled / bots_allowed / copying_allowed —
    user-set, timestamped, in the audit stream. Defaults keep everything
    read-only."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"), index=True)
    label: Mapped[str] = mapped_column(String(120))
    login: Mapped[str | None] = mapped_column(String(64))          # venue-side account id (MT5 login etc.)
    environment: Mapped[str] = mapped_column(String(16), default="paper")  # paper | demo | live (§44.9: surfaced prominently)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    balance: Mapped[float] = mapped_column(Float, default=100_000.0)
    equity: Mapped[float] = mapped_column(Float, default=100_000.0)
    live_permitted: Mapped[bool] = mapped_column(Boolean, default=False)  # ceremony-gated (§23.3)

    api_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    bots_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    copying_allowed: Mapped[bool] = mapped_column(Boolean, default=False)

    rails: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {
            "allowlist": [],              # empty = nothing allowed for entries; exits always allowed (§48.2)
            "max_open_positions": 5,
            "daily_loss_limit": 0.05,     # fraction of day-start equity (D18: 5% default)
            "max_orders_per_day": 200,
            "trading_hours": None,        # per-instrument session wins (§48.2)
        },
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Order(Base):
    """§45.12's normalized order model, persisted. The client order id is the
    idempotency key — unique index enforces relay duplicate protection at the
    record level (§28.1)."""

    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("client_order_id"), Index("ix_orders_account_status", "account_id", "status"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    surface: Mapped[str] = mapped_column(String(32), default="manual")  # ticket | chart | pine | bot | copy | agent | webhook
    source_ref: Mapped[str | None] = mapped_column(String(64))          # group/leg/bot/room id (polymorphic source)

    instrument: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(4))        # buy | sell
    type: Mapped[str] = mapped_column(String(16))       # market | limit | stop | stop_limit
    quantity: Mapped[float] = mapped_column(Float)
    limit_price: Mapped[float | None] = mapped_column(Float)
    stop_price: Mapped[float | None] = mapped_column(Float)
    time_in_force: Mapped[str] = mapped_column(String(16), default="gtc")

    protective: Mapped[dict] = mapped_column(JSON, default=lambda: {"sl": None, "tp": None, "trailing": None})

    status: Mapped[str] = mapped_column(String(24), default="formed")
    # formed -> dispatched -> working -> (partially_filled)? -> filled | cancelled | rejected
    venue_order_id: Mapped[str | None] = mapped_column(String(64))
    reject_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Fill(Base):
    """Fills land append-only as they happen; the journal's ingestion picks
    them up in the same motion (§48.3). venue_fill_id unique catches venue-side
    duplicates during reconciliation (§28.1)."""

    __tablename__ = "fills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    venue_fill_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=True)
    qty: Mapped[float] = mapped_column(Float)
    price: Mapped[float] = mapped_column(Float)
    fee: Mapped[float] = mapped_column(Float, default=0.0)
    slippage_bps: Mapped[float | None] = mapped_column(Float)  # §48.12: fill vs intent-time opposite side
    filled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Position(Base):
    """Maintained by reconciliation to match venue truth (§24.2) — never
    trusts the relay's view alone."""

    __tablename__ = "positions"
    __table_args__ = (Index("ix_positions_account_instrument", "account_id", "instrument"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument: Mapped[str] = mapped_column(String(32))
    qty: Mapped[float] = mapped_column(Float, default=0.0)     # signed: + long, - short
    avg_price: Mapped[float | None] = mapped_column(Float)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="open")
    truth_label: Mapped[str] = mapped_column(String(16), default="computed")  # §55.6: declared | inferred | computed | simulated


class RelayEvent(Base):
    """The hash-chained audit chain (§23.4): append-only, no updates by
    policy. Covers order intents, rail decisions, fills, reconciliation
    corrections, permission changes, key ceremonies, copy-group transitions."""

    __tablename__ = "relay_events"
    __table_args__ = (Index("ix_relayevents_chained", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(48))   # intent | rail | dispatch | ack | fill | correction | ceremony | kill | ...
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    chained_hash: Mapped[str] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class KillSwitch(Base):
    """Two switches by owner decision (D8): stop_new_intents and flatten_everything.
    Both survive restarts; a kill-switch-on crash stays killed (fail-safe)."""

    __tablename__ = "kill_switches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[str] = mapped_column(String(24))   # platform | venue | account | strategy
    scope_id: Mapped[int | None] = mapped_column(Integer)   # venue/account/strategy id, None for platform
    stop_intents: Mapped[bool] = mapped_column(Boolean, default=False)
    flatten: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ReconciliationEvent(Base):
    """One reconciliation cycle for one account (§24.2, §55.1): what the
    venue said, what the platform had, what was corrected. The venue's word
    wins one-directionally — the platform corrects toward the venue, never
    the reverse. Every corrected field carries the venue's confidence label
    (§55.6: declared | inferred | computed | simulated — never silently
    upgraded), and each divergent cycle bumps the disagreement metric that
    §62 tracks against its <0.5% budget."""

    __tablename__ = "reconciliation_events"
    __table_args__ = (Index("ix_recon_account_id", "account_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    divergences: Mapped[list] = mapped_column(JSON, default=list)
    # each: {kind, instrument, platform, venue, action, label}
    positions_corrected: Mapped[int] = mapped_column(Integer, default=0)
    positions_closed: Mapped[int] = mapped_column(Integer, default=0)
    disagree: Mapped[bool] = mapped_column(Boolean, default=False)
    venue_label: Mapped[str] = mapped_column(String(16), default="inferred")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EquityAnchor(Base):
    """The daily-loss rail's day-start anchor (§48.2 rail 3, D18).

    Rail 3 measures the day's loss against the account's equity **at the
    day's start**. Before this table existed the relay used the account's
    live equity column as the denominator, which re-anchored itself as the
    day went — a losing day slowly reset its own limit. One row per
    (account, trading day); the first read of the day writes it, and
    nothing rewrites it afterwards. New table, not a new column, so an
    existing deployment picks it up from `init_db()`/migrations without a
    destructive ALTER.
    """

    __tablename__ = "equity_anchors"
    __table_args__ = (UniqueConstraint("account_id", "day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    day: Mapped[str] = mapped_column(String(10))          # YYYY-MM-DD (UTC trading day)
    equity: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
