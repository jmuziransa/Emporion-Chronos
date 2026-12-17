"""Community domain (Plan §37, §39, §59, §60) — the marketplace's
listings and purchases (70/30), the agent grants that gate the MCP
surface, and the webhook endpoints with their delivery ledger."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow

PLATFORM_SHARE_NUM = 70      # §37: the marketplace's 70/30 split, from the record


class StrategyListing(Base):
    """§37: a listed strategy — a block spec with a price. The record
    (live fills only, §55.6) is what the certificate scores; the listing
    never outruns it."""

    __tablename__ = "strategy_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(500), default="")
    spec: Mapped[dict] = mapped_column(JSON, default=dict)   # the §36.3 block spec
    price_cents: Mapped[int] = mapped_column(Integer, default=0)
    live_only: Mapped[bool] = mapped_column(Boolean, default=False)  # §37: live fills only
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Purchase(Base):
    """One sale, with the split computed at purchase time and kept — the
    record of who was paid what, forever."""

    __tablename__ = "purchases"
    __table_args__ = (Index("ix_purchases_listing", "listing_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("strategy_listings.id"), index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    price_cents: Mapped[int] = mapped_column(Integer)
    author_share_cents: Mapped[int] = mapped_column(Integer)
    platform_share_cents: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentGrant(Base):
    """§59: the MCP surface's grant table. An agent acts only with an
    explicit grant naming the exact tool and the account scope — the
    default is nothing, and grants are revocable."""

    __tablename__ = "agent_grants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    tool: Mapped[str] = mapped_column(String(64))           # read_positions | place_intent | ...
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WebhookEndpoint(Base):
    """§60: an outbound webhook — events, a URL, a signing secret. The
    payload is HMAC-SHA256 signed; the receiver verifies, never trusts."""

    __tablename__ = "webhook_endpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    secret: Mapped[str] = mapped_column(String(120))
    events: Mapped[dict] = mapped_column(JSON, default=lambda: {"fills": True, "alerts": True})
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WebhookDelivery(Base):
    """The delivery ledger (§60): every attempt recorded — sent, failed,
    with the response's word. An endpoint that keeps failing is visible,
    not silently dropped."""

    __tablename__ = "webhook_deliveries"
    __table_args__ = (Index("ix_webhookdeliveries_endpoint", "endpoint_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    endpoint_id: Mapped[int] = mapped_column(ForeignKey("webhook_endpoints.id"), index=True)
    event: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    signature: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | sent | failed
    response_status: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
