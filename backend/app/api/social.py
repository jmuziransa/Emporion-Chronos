"""The social API (Plan §37) — leaderboards, profiles, ideas with
platform-scored outcomes, the honest feed, chat with moderation, and
copy discovery. Public chat never carries trading authority; the join
action routes to the copy-group flow (a rail action, audited)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.social import (discovery, feed, leaderboard, moderate,
                              post_message, profile, room_messages, score_idea)
from ..models.identity import User
from ..models.social import (ChatMembership, ChatMessage, ChatRoom, Idea,
                             IdeaEngagement, IdeaOutcome, TraderProfile)
from .deps import get_current_user

router = APIRouter(prefix="/api/social", tags=["social"])


# -- leaderboards + discovery (§37.1, §37.6) ---------------------------------------

@router.get("/leaderboard")
def get_leaderboard(min_days: int = 1,
                    user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """Verified leaderboards: certified records only, composite risk
    score (never raw return), low band first."""
    return leaderboard(db, require_days=max(1, min_days))


@router.get("/discovery")
def get_discovery(risk_band: str | None = None, min_record_days: int = 90,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    if risk_band and risk_band not in ("low", "moderate", "high"):
        raise HTTPException(422, "risk_band must be low, moderate, or high")
    return discovery(db, risk_band=risk_band, min_record_days=max(1, min_record_days))


# -- profiles (§37.2) ----------------------------------------------------------------

class BioUpdate(BaseModel):
    bio: str


@router.get("/profiles/{user_id}")
def get_profile(user_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    return profile(db, user_id)


@router.put("/profiles/me/bio")
def update_bio(body: BioUpdate, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    """The bio is the only editable field on a profile — the numbers
    come from the ledger, never a form (§37.2)."""
    row = db.scalars(select(TraderProfile).where(
        TraderProfile.user_id == user.id)).first()
    if row is None:
        row = TraderProfile(user_id=user.id)
        db.add(row)
    row.bio = body.bio[:2000]
    db.commit()
    return {"user_id": user.id, "bio": row.bio}


# -- ideas (§37.3, §37.7) ---------------------------------------------------------------

class IdeaBody(BaseModel):
    symbol: str
    timeframe: str = "H1"
    direction: str = "long"
    title: str
    analysis: str = ""
    plan: dict          # entry_zone [lo, hi], stop, targets [], invalidation
    chart_snapshot: dict = {}


def _own_idea(db: Session, user: User, idea_id: int) -> Idea:
    row = db.get(Idea, idea_id)
    if row is None or (row.author_id != user.id and row.status != "published"):
        raise HTTPException(404, "idea not found")
    return row


@router.post("/ideas", status_code=201)
def publish_idea(body: IdeaBody, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    """A structured plan is required — the platform scores the outcome
    from it (§37.3); an idea without structure cannot be scored honestly."""
    if body.direction not in ("long", "short"):
        raise HTTPException(422, "direction must be long or short")
    plan = body.plan or {}
    entry, stop, targets = plan.get("entry_zone"), plan.get("stop"), plan.get("targets")
    if not (isinstance(entry, list) and len(entry) == 2
            and stop is not None and isinstance(targets, list) and targets):
        raise HTTPException(422, "the plan needs entry_zone [lo, hi], stop, "
                                  "and at least one target — structured, so the "
                                  "platform can score the outcome")
    row = Idea(author_id=user.id, symbol=body.symbol.upper(),
               timeframe=body.timeframe, direction=body.direction,
               title=body.title, analysis=body.analysis,
               plan=plan, chart_snapshot=body.chart_snapshot)
    db.add(row)
    db.commit()
    return {"id": row.id, "status": "published",
            "outcome": "open — scored by the platform as bars record"}


@router.get("/ideas")
def list_ideas(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Idea).where(Idea.status == "published")
                      .order_by(Idea.id.desc())).all()
    outcomes = {o.idea_id: o for o in db.scalars(select(IdeaOutcome)).all()}
    return [{"id": i.id, "author_id": i.author_id, "title": i.title,
             "symbol": i.symbol, "timeframe": i.timeframe,
             "direction": i.direction, "plan": i.plan, "analysis": i.analysis,
             "created_at": i.created_at.isoformat(),
             "outcome": outcomes[i.id].outcome if i.id in outcomes else None,
             "outcome_detail": outcomes[i.id].detail if i.id in outcomes else ""}
            for i in rows]


@router.post("/ideas/{idea_id}/score")
def score(idea_id: int, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    """Compute the outcome from the record's bars — the platform scores,
    never the author (§37.3)."""
    idea = _own_idea(db, user, idea_id)
    outcome = score_idea(db, idea)
    return {"idea_id": idea.id, "outcome": outcome.outcome,
            "detail": outcome.detail, "bars_examined": outcome.bars_examined}


@router.post("/ideas/{idea_id}/engage/{kind}")
def engage(idea_id: int, kind: str, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    """§37.7: engagement that measures intention — a save outranks a
    reaction. There is no boost kind; there never will be."""
    if kind not in ("save", "react"):
        raise HTTPException(422, "kind must be save or react")
    _own_idea(db, user, idea_id)
    existing = db.scalars(select(IdeaEngagement).where(
        IdeaEngagement.idea_id == idea_id, IdeaEngagement.user_id == user.id,
        IdeaEngagement.kind == kind)).first()
    if existing is None:
        db.add(IdeaEngagement(idea_id=idea_id, user_id=user.id, kind=kind))
        db.commit()
    return {"idea_id": idea_id, "kind": kind, "engaged": True}


@router.get("/feed")
def get_feed(limit: int = 50, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    """The idea feed, ranked honestly by construction (§37.7) — the
    formula ships in the response."""
    return feed(db, limit=max(1, min(limit, 100)))


# -- chat + moderation (§37.4) -------------------------------------------------------------

class RoomCreate(BaseModel):
    slug: str
    kind: str = "symbol"        # symbol | strategy | workspace | team
    subject: str = ""
    is_private: bool = False


class MessageBody(BaseModel):
    body: str


class ModerateBody(BaseModel):
    action: str                 # mute | remove_message | ban
    target_user_id: int | None = None
    target_message_id: int | None = None
    reason: str
    minutes: int | None = None   # mutes/bans expire


@router.post("/rooms", status_code=201)
def create_room(body: RoomCreate, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    if body.kind not in ("symbol", "strategy", "workspace", "team"):
        raise HTTPException(422, "unknown room kind")
    existing = db.scalars(select(ChatRoom).where(
        ChatRoom.slug == body.slug)).first()
    if existing is not None:
        raise HTTPException(409, "a room with that slug exists")
    room = ChatRoom(slug=body.slug, kind=body.kind, subject=body.subject,
                    is_private=body.is_private, created_by=user.id)
    db.add(room)
    db.flush()          # the membership row needs the room's id
    if body.is_private:
        db.add(ChatMembership(room_id=room.id, user_id=user.id))
    db.commit()
    return {"id": room.id, "slug": room.slug, "kind": room.kind,
            "is_private": room.is_private}


@router.get("/rooms")
def list_rooms(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """Public rooms, plus the caller's private rooms. A symbol room
    carries the symbol's quality state (§27.1) so a quarantined feed is
    visible in its own chat."""
    from ..core.hotstore import get_hotstore

    rooms = db.scalars(select(ChatRoom)).all()
    out = []
    for room in rooms:
        if room.is_private:
            member = db.scalars(select(ChatMembership).where(
                ChatMembership.room_id == room.id,
                ChatMembership.user_id == user.id)).first()
            if member is None:
                continue
        quality = None
        if room.kind == "symbol":
            # §27.1: the data plane publishes the symbol's quality state;
            # a quarantined feed is visible in its own chat room
            quality = get_hotstore().get_state(
                f"quality:{room.subject or room.slug.upper()}")
        out.append({"id": room.id, "slug": room.slug, "kind": room.kind,
                    "subject": room.subject, "is_private": room.is_private,
                    "quality_state": quality})
    return out


def _room(db: Session, room_id: int) -> ChatRoom:
    room = db.get(ChatRoom, room_id)
    if room is None:
        raise HTTPException(404, "room not found")
    return room


@router.post("/rooms/{room_id}/messages", status_code=201)
def send_message(room_id: int, body: MessageBody,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    room = _room(db, room_id)
    if room.is_private:
        member = db.scalars(select(ChatMembership).where(
            ChatMembership.room_id == room.id,
            ChatMembership.user_id == user.id)).first()
        if member is None:
            raise HTTPException(403, "private room — membership required")
    message, rejection = post_message(db, room, user, body.body[:2000])
    if message is None:
        return {"posted": False, "reason": rejection}
    return {"posted": True, "message_id": message.id}


@router.get("/rooms/{room_id}/messages")
def get_messages(room_id: int, limit: int = 100,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    room = _room(db, room_id)
    return room_messages(db, room, limit=max(1, min(limit, 500)))


@router.post("/rooms/{room_id}/moderate")
def moderate_room(room_id: int, body: ModerateBody,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """Moderation with a reason, always — mutes and bans expire, removed
    messages are hidden (not deleted), and the action lands on the audit
    chain. The room's creator moderates; a fuller role model arrives
    with workspaces (§26.5)."""
    room = _room(db, room_id)
    if room.created_by != user.id:
        raise HTTPException(403, "only the room's creator moderates for now")
    from datetime import timedelta as td

    until = None
    if body.action in ("mute", "ban") and body.minutes:
        until = datetime.utcnow().replace(tzinfo=None) + td(minutes=body.minutes)
    try:
        row = moderate(db, user.id, room, body.action,
                       target_user_id=body.target_user_id,
                       target_message_id=body.target_message_id,
                       reason=body.reason, until=until)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"id": row.id, "action": row.action, "reason": row.reason,
            "until": row.until.isoformat() if row.until else None}
