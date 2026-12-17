"""The MT5 fleet (Plan §15, §46) — machines, broker servers, terminals,
and the per-terminal symbol cache.

The unit of membership is the account (§46): an MT5 terminal IS an account
with a terminal transport. A machine is one of the user's computers; a
terminal is one MT5 terminal instance on it (identified by machine +
broker server + login). The EA inside the terminal connects IN to the
platform over the bridge (WebSocket + JSON, D16) and authenticates with a
per-terminal token — the terminal never holds platform credentials, and
the platform never holds the MT5 password (the terminal already has it)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class Machine(Base):
    """§15: one of the user's computers running terminals. Discovered by
    the bridge (the EA reports its machine fingerprint), not hand-typed."""

    __tablename__ = "machines"
    __table_args__ = (UniqueConstraint("owner_id", "fingerprint"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    fingerprint: Mapped[str] = mapped_column(String(64))     # EA-computed stable id
    agent_version: Mapped[str] = mapped_column(String(32), default="")
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MT5Server(Base):
    """§15: an MT5 broker server (the 'IC Markets-Live01' in the terminal's
    server list). Named exactly as the terminal reports it — the mapping
    never guesses broker names."""

    __tablename__ = "mt5_servers"
    __table_args__ = (UniqueConstraint("name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    broker: Mapped[str] = mapped_column(String(120), default="")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Terminal(Base):
    """§15/§46: one MT5 terminal instance, linked to a platform account —
    the account IS the terminal membership. The token authenticates the
    EA's bridge connection; it is shown once at creation (only the hash is
    stored). state: pending (created, never connected) | linked (account
    bound) | offline/online live in the bridge hub, not the table."""

    __tablename__ = "terminals"
    __table_args__ = (UniqueConstraint("machine_id", "server_id", "login"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id"), index=True)
    server_id: Mapped[int] = mapped_column(ForeignKey("mt5_servers.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    login: Mapped[str] = mapped_column(String(64))
    label: Mapped[str | None] = mapped_column(String(120))
    token_hash: Mapped[str] = mapped_column(String(64))       # sha256 hex
    environment: Mapped[str] = mapped_column(String(16), default="demo")  # demo | live (§44.9)
    state: Mapped[str] = mapped_column(String(16), default="pending")
    heartbeat_s: Mapped[int] = mapped_column(Integer, default=15)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SymbolCache(Base):
    """§45.3: the per-terminal symbol truth — what the terminal's own
    SymbolSelect/SymbolInfoDouble says, cached from the EA's reports. The
    mapping profile's currency: mt5_symbol <-> platform_symbol, with the
    contract details that sizing needs (§46.4's contract_ratio comes
    from here). Never hand-edited: the EA is the only writer."""

    __tablename__ = "symbol_cache"
    __table_args__ = (UniqueConstraint("terminal_id", "mt5_symbol"),
                      Index("ix_symbolcache_terminal", "terminal_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    terminal_id: Mapped[int] = mapped_column(ForeignKey("terminals.id"), index=True)
    mt5_symbol: Mapped[str] = mapped_column(String(48))
    platform_symbol: Mapped[str] = mapped_column(String(48), default="")
    contract_size: Mapped[float] = mapped_column(Float, default=100_000.0)
    volume_min: Mapped[float] = mapped_column(Float, default=0.01)
    volume_step: Mapped[float] = mapped_column(Float, default=0.01)
    volume_max: Mapped[float] = mapped_column(Float, default=100.0)
    digits: Mapped[int] = mapped_column(Integer, default=5)
    trade_allowed: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
