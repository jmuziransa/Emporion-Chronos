"""The replay API (Plan §54.1, §36.7) — the practice session over HTTP:
create with instrument/timeframe, step forward, play/pause with a speed,
jump to a date, place orders against the historical stream, and read the
journal back — replay-flagged, always."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.replay import TIMEFRAMES, ReplayEngine
from ..models.identity import User
from ..models.practice import ReplaySession
from .deps import get_current_user

router = APIRouter(prefix="/api/replay", tags=["replay"])


class SessionCreate(BaseModel):
    symbol: str
    timeframe: str = "M1"
    start_ts: datetime | None = None      # the range's first bar


class StepRequest(BaseModel):
    n: int = 1


class PlayRequest(BaseModel):
    speed: float = 1.0                    # bars per second


class OrderRequest(BaseModel):
    side: str
    type: str = "market"
    quantity: float
    limit_price: float | None = None


class JumpRequest(BaseModel):
    ts_ms: int


def _own_session(db: Session, user: User, session_id: int) -> ReplaySession:
    row = db.get(ReplaySession, session_id)
    if row is None or row.owner_id != user.id:
        raise HTTPException(404, "replay session not found")
    return row


def _engine() -> ReplayEngine:
    return ReplayEngine()


@router.post("/sessions", status_code=201)
def create_session(body: SessionCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        session = _engine().create_session(db, user.id, body.symbol,
                                           body.timeframe, body.start_ts)
    except KeyError as exc:
        raise HTTPException(422, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    view = _engine().visible(db, session, limit=5)
    return {"session_id": session.id, "account_id": session.account_id,
            "symbol": session.symbol, "timeframe": session.timeframe,
            "state": session.state, "cursor": view["cursor"],
            "total": view["total"], "first_bars": view["bars"]}


@router.get("/sessions/{session_id}/bars")
def get_bars(session_id: int, limit: int = 500,
             user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    """The visible window — hide-forward enforced server-side: nothing
    beyond the cursor ever leaves this endpoint."""
    session = _own_session(db, user, session_id)
    return _engine().visible(db, session, limit=limit)


@router.post("/sessions/{session_id}/step")
def step(session_id: int, body: StepRequest, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    session = _own_session(db, user, session_id)
    report = _engine().step(db, session, body.n)
    return {"cursor": report.cursor, "new_bar": report.new_bar,
            "fills": report.fills, "pending": len(session.pending or []),
            "total": session.total_bars}


@router.post("/sessions/{session_id}/play")
def play(session_id: int, body: PlayRequest, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    session = _own_session(db, user, session_id)
    session.state = "playing"
    session.speed = max(0.1, body.speed)
    db.commit()
    return {"state": session.state, "speed": session.speed}


@router.post("/sessions/{session_id}/pause")
def pause(session_id: int, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    session = _own_session(db, user, session_id)
    session.state = "paused"
    db.commit()
    return {"state": session.state}


@router.post("/sessions/{session_id}/jump")
def jump(session_id: int, body: JumpRequest, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    session = _own_session(db, user, session_id)
    try:
        report = _engine().jump(db, session, body.ts_ms)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"cursor": report.cursor, "new_bar": report.new_bar, "fills": report.fills}


@router.post("/sessions/{session_id}/orders")
def place_order(session_id: int, body: OrderRequest,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    """The ticket, against history: the SAME rails, a venue that rests the
    order until the stream advances, and fills simulated by the same
    cost model the backtester pays (§54.1)."""
    session = _own_session(db, user, session_id)
    result = _engine().place_order(
        db, session, side=body.side, type_=body.type,
        quantity=body.quantity, limit_price=body.limit_price)
    if not result["ok"]:
        return {**result, "detail": "the rails' verdict (§48.9)"}
    return result


@router.get("/sessions/{session_id}/journal")
def journal(session_id: int, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """The practice journal — replay-flagged, never performance."""
    session = _own_session(db, user, session_id)
    return _engine().journal(db, session)
