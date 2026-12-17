"""The bot pool (Plan §14) — strategies run as accounts' members, through
the same relay every surface uses.

A bot deployment binds (account, symbol, timeframe) to a strategy spec
(JSON — the same block spec the no-code builder emits, §36.3). The pool
cycle runs each deployment: pull the account's recent bars from the hot
store, compute the target position, converge the diff through the relay
with surface="bot" — the seven rails still gate it, the journal still
feeds, and §44.2's bots_allowed attestation is the pool's entry ticket.

The HFT lane (§14.4): deployments with interval under the lane threshold
run on the fast cycle — same rails, same relay, tighter cadence. The lane
is a scheduling class, not a privilege: the rails cannot be bought off.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class BotDeployment(Base):
    """One strategy running on one account. `spec` is the block spec:
    {"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.1}."""

    __tablename__ = "bot_deployments"
    __table_args__ = (Index("ix_botdeployments_account", "account_id", "state"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    symbol: Mapped[str] = mapped_column(String(32))
    timeframe: Mapped[str] = mapped_column(String(4), default="M1")
    spec: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(16), default="running")   # running | stopped
    interval_s: Mapped[float] = mapped_column(Float, default=5.0)       # the HFT lane: < 1.0
    hft: Mapped[bool] = mapped_column(Boolean, default=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_target: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
