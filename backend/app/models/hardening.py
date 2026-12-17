"""Hardening domain (Plan §23.3, §56) — sealed secrets and the live-trading
ceremony record.

- SealedSecret: venue credentials / terminal tokens, envelope-encrypted
  by the vault (never in the clear in the database).
- CeremonyRecord: the §23.3 live-trading ceremony — who passed which
  checklist, when, before live_permitted was set on the account. Going
  live is a deliberate act with witnesses; the record IS the ceremony.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Integer, String,
                        Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class SealedSecret(Base):
    """One vault-held secret, addressed by (scope, ref, name): scope
    'account' + ref 7 + name 'matchtrader' is the Match-Trader credential
    for account 7. The payload is a v1-sealed Fernet token (§56)."""

    __tablename__ = "sealed_secrets"
    __table_args__ = (UniqueConstraint("scope", "ref_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope: Mapped[str] = mapped_column(String(24))       # account | terminal | webhook | ...
    ref_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(64))
    sealed: Mapped[str] = mapped_column(Text)             # v1:<fernet token>
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CeremonyRecord(Base):
    """§23.3's live-trading ceremony: the checklist as it was actually
    answered, on the audit-visible record, before live_permitted flips."""

    __tablename__ = "ceremony_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    passed: Mapped[bool] = mapped_column(Boolean, default=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
