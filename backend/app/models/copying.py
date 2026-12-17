"""Copy-trading domain (Plan §19 Table 9 + §49.12's configuration schema +
§8's Phase 0 options).

The engine's unit of membership is the account, not the terminal (§46): an
MT5 terminal is an account with a terminal transport. A copy group has one
leader account; legs are follower accounts. The Phase 0 options — per-leg
symbol/magic/comment filters (§8.1), the lot refiner (§8.2), delay controls
(§8.3) — live on the leg as JSONB, versioned by reference like every profile
(§49.12's invariants)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base
from .identity import utcnow


class CopyGroup(Base):
    """§49.12: copy_groups (id, owner, leader_account_id, halt_policy,
    created_at, closed_at, closing_record_id)."""

    __tablename__ = "copy_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    leader_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    halt_policy: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {"on_leader_disconnect_min": 15, "on_leg_breach": "halt_leg"},
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    legs: Mapped[list["CopyLeg"]] = relationship(back_populates="group", cascade="all,delete")


class CopyLeg(Base):
    """§49.12: copy_legs — one follower account's membership, with its sizing
    profile, mapping profile, symbol filter, direction mode, ceilings, state.
    The Phase 0 options ride here as JSONB:

    - ``filters``  — §8.1: {symbols: {allow, deny, map}, magic: {allow, deny},
      comments: {allow, deny}, direction: same|inverse|both}
    - ``sizing_profile`` — §8.2/§46.4: {mode, multiplier, fixed_lots, risk_pct,
      equity_mode} plus ``lot_refiner``: {min_lots, max_lots}
    - ``delay``    — §8.3: {type: none|range, min_ms, max_ms}
    """

    __tablename__ = "copy_legs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("copy_groups.id"), index=True)
    follower_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    label: Mapped[str | None] = mapped_column(String(120))

    # -- Phase 0 options (§8) — planner-stage configuration
    filters: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {
            "symbols": {"allow": [], "deny": [], "map": {}},
            "magic": {"allow": [], "deny": []},
            "comments": {"allow": [], "deny": []},
            "direction": "same",
        },
    )
    sizing_profile: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {
            "mode": "multiplier",          # fixed | multiplier | risk_pct | equity_proportional
            "multiplier": 1.0,
            "fixed_lots": 0.10,
            "risk_pct": 1.0,
            "lot_refiner": {"min_lots": 0.0, "max_lots": 0.0},  # 0 = unbounded (§8.2)
        },
    )
    delay: Mapped[dict] = mapped_column(
        JSON, default=lambda: {"type": "none", "min_ms": 0, "max_ms": 0}
    )
    mapping_profile_id: Mapped[int | None] = mapped_column(Integer)

    # -- §49.6 leg settings
    max_lot_ceiling: Mapped[float] = mapped_column(Float, default=0.0)  # 0 = off
    halt_on_divergence_pct: Mapped[float] = mapped_column(Float, default=0.0)
    resync_default: Mapped[str] = mapped_column(String(16), default="ask")  # ask | batch
    state: Mapped[str] = mapped_column(String(24), default="active")  # active | halted | closed
    halted_reason: Mapped[str | None] = mapped_column(String(255))
    paused: Mapped[bool] = mapped_column(Boolean, default=False)  # §3.2: pause without delete

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    group: Mapped["CopyGroup"] = relationship(back_populates="legs")


class CopierLog(Base):
    """§8.1/§8.4: copier_logs already records every planner decision; Phase 0
    exposes them. Levels: debug | info | skip | warn | error | halt."""

    __tablename__ = "copier_logs"
    __table_args__ = (Index("ix_copierlogs_leg_ts", "leg_id", "ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # cursor pagination key
    group_id: Mapped[int] = mapped_column(ForeignKey("copy_groups.id"), index=True)
    leg_id: Mapped[int | None] = mapped_column(ForeignKey("copy_legs.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(16), default="info")
    event: Mapped[str] = mapped_column(String(64))           # e.g. leader_trade, skipped, deferred, applied, rejected
    reason: Mapped[str | None] = mapped_column(String(255))  # §8.1: skip reason, user-visible
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class DeferredIntent(Base):
    """§8.3: deferred_intents (id, copier_id, payload JSON, due_at). The same
    defer mechanism the news filter needs (§6.2): delay controls compute
    due_at from a user range, the news filter from an event window. A
    deferred intent that fails execution is retried once, then logged."""

    __tablename__ = "deferred_intents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    leg_id: Mapped[int] = mapped_column(ForeignKey("copy_legs.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(16), default="waiting")  # waiting | applied | failed
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CopyShadow(Base):
    """§49.12's copy_state — the engine's crash-recoverable checkpoint per
    (leg, instrument): the target net it is converging to, the shadow
    ledger of what it has actually submitted, and the rebase offset that
    preserves an intentional deviation. Table state, not process state:
    after a crash the engine resumes from these rows instead of
    reconciling from zero."""

    __tablename__ = "copy_shadows"
    __table_args__ = (UniqueConstraint("leg_id", "instrument"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    leg_id: Mapped[int] = mapped_column(ForeignKey("copy_legs.id"), index=True)
    instrument: Mapped[str] = mapped_column(String(32))          # platform-canonical follower symbol
    leader_instrument: Mapped[str] = mapped_column(String(32))   # the leader symbol it tracks
    target_qty: Mapped[float] = mapped_column(Float, default=0.0)     # signed lots
    shadow_qty: Mapped[float] = mapped_column(Float, default=0.0)     # the engine's book of submitted net
    rebase_offset: Mapped[float] = mapped_column(Float, default=0.0)  # §46.4: accepted deviation
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CopyEvent(Base):
    """§49.12: group_events — the audit-style stream: diff applied, rail
    verdicts, halts, resumes, rebases, resyncs. The §49.5 worked session is
    this table's contents for one morning."""

    __tablename__ = "copy_events"
    __table_args__ = (UniqueConstraint("id", "leg_id"), Index("ix_copyevents_group_ts", "group_id", "ts"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("copy_groups.id"), index=True)
    leg_id: Mapped[int | None] = mapped_column(ForeignKey("copy_legs.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[str] = mapped_column(String(48))   # diff_applied | rail_reject | halt | resume | rebase | resync | divergence
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
