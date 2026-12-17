"""The community layer (Plan §37) — profiles, ideas, chat, moderation.

The rule that shapes every table here: certified numbers come from the
ledger, not from a form. A profile aggregates what the platform already
measures (certificates, ideas, listings, followers); a bio is the only
free text that claims nothing. Ideas carry STRUCTURED plans so the
platform can score their outcomes itself (§37.3) — an idea's author
never reports whether it worked. Chat is social, never trading
authority: no signal in chat counts as anything (§37.4)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class TraderProfile(Base):
    """§37.2: a profile is a leaderboard row expanded. The bio is the only
    editable field; the numbers are computed from the record at read
    time (the privacy default is certified-only: no account-level data)."""

    __tablename__ = "trader_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    bio: Mapped[str] = mapped_column(String(2000), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Idea(Base):
    """§37.3: an idea publishes a chart snapshot (drawing objects
    preserved), the analysis text, and a STRUCTURED plan — entry zone,
    stop, targets, invalidation — structured so the platform can score
    the outcome itself: hit target, stopped, or open."""

    __tablename__ = "ideas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    timeframe: Mapped[str] = mapped_column(String(4))
    direction: Mapped[str] = mapped_column(String(6))          # long | short
    title: Mapped[str] = mapped_column(String(160))
    analysis: Mapped[str] = mapped_column(String(4000), default="")
    plan: Mapped[dict] = mapped_column(JSON, default=dict)     # entry_zone, stop, targets, invalidation
    chart_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)   # §35.6 objects
    status: Mapped[str] = mapped_column(String(16), default="published")  # published | under_review
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IdeaOutcome(Base):
    """The platform-scored outcome — computed from the record's bars
    after publication, never self-reported. One row per idea."""

    __tablename__ = "idea_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), unique=True, index=True)
    outcome: Mapped[str] = mapped_column(String(12))    # hit_target | stopped | open
    detail: Mapped[str] = mapped_column(String(255), default="")
    bars_examined: Mapped[int] = mapped_column(Integer, default=0)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IdeaEngagement(Base):
    """§37.7: engagement that measures intention — saves and reactions.
    A reaction is an emotion; a save is an intention; the ranking weighs
    them accordingly. No boost field exists anywhere (no paid placement)."""

    __tablename__ = "idea_engagements"
    __table_args__ = (UniqueConstraint("idea_id", "user_id", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))         # save | react
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatRoom(Base):
    """§37.4: rooms per symbol or strategy, plus private workspace/team
    rooms. Public rooms are moderated; a symbol room displays the
    symbol's quality state so a quarantined feed is visible in its own
    chat."""

    __tablename__ = "chat_rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(10))        # symbol | strategy | workspace | team
    subject: Mapped[str] = mapped_column(String(64), default="")   # the symbol / strategy id
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatMembership(Base):
    """Private rooms' membership (public rooms are open)."""

    __tablename__ = "chat_memberships"
    __table_args__ = (UniqueConstraint("room_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("chat_rooms.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatMessage(Base):
    """Every message carries its author. A moderated message is HIDDEN
    with its reason, never deleted — the action is audited."""

    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chatmsgs_room", "room_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("chat_rooms.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    hidden_reason: Mapped[str | None] = mapped_column(String(255))


class ModerationAction(Base):
    """§37.4: mute, remove message, ban with reason — every action an
    audited event (the audit chain append lives in the engine)."""

    __tablename__ = "moderation_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("chat_rooms.id"), index=True)
    moderator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(16))      # mute | remove_message | ban
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    target_message_id: Mapped[int | None] = mapped_column(ForeignKey("chat_messages.id"))
    reason: Mapped[str] = mapped_column(String(255))
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # mutes/bans expire
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProfileFollower(Base):
    """Follow counts for profiles — a follower opted into a trader's
    activity, distinct from copy trading (which is a rail action)."""

    __tablename__ = "profile_followers"
    __table_args__ = (UniqueConstraint("leader_id", "follower_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    leader_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    follower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
