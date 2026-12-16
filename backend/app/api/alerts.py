"""Calendar + alerts API — the Phase 0 alert path's surface: the calendar
ingest (§6), per-user alert rules (§16.3), the user's alert stream (SSE) and
the delivery ledger (§57.3)."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.events import get_bus
from ..engines.alerts import fire_calendar_event, get_alert_engine
from ..models.identity import User
from ..models.news import AlertDelivery, AlertRule, NewsEvent
from .deps import get_current_user

router = APIRouter(prefix="/api/news", tags=["news-and-alerts"])


# --- the calendar (§6) -------------------------------------------------------

class CalendarEventIn(BaseModel):
    event_type: str
    country: str | None = None
    impact: str = "medium"
    event_time: datetime
    consensus: float | None = None
    prior: float | None = None
    actual: float | None = None
    symbols: list[str] = Field(default_factory=list)
    title: str | None = None
    source: str = "internal"


@router.get("/calendar")
def list_calendar(from_time: datetime | None = None, to_time: datetime | None = None,
                  impact: str | None = None,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(NewsEvent).where(NewsEvent.kind == "calendar")
    if from_time:
        stmt = stmt.where(NewsEvent.event_time >= from_time)
    if to_time:
        stmt = stmt.where(NewsEvent.event_time <= to_time)
    if impact:
        stmt = stmt.where(NewsEvent.impact == impact)
    rows = list(db.scalars(stmt.order_by(NewsEvent.event_time).limit(1000)))
    return [
        {"id": r.id, "event_type": r.event_type, "country": r.country, "impact": r.impact,
         "event_time": r.event_time.isoformat(), "consensus": r.consensus, "prior": r.prior,
         "actual": r.actual, "symbols": r.symbols, "title": r.title, "source": r.source}
        for r in rows
    ]


@router.post("/calendar", status_code=201)
async def ingest_calendar_event(body: CalendarEventIn,
                                user: User = Depends(get_current_user),
                                db: Session = Depends(get_db)) -> dict:
    """Ingest one calendar event (the vendor adapter / GDELT / manual seed)
    and fire the alert path — the Phase 0 gate: a matching alert reaches the
    logged-in user within 2 seconds (§42.5)."""
    row = NewsEvent(kind="calendar", **body.model_dump())
    db.add(row)
    db.commit()
    deliveries = await fire_calendar_event(db, {
        "event_type": row.event_type, "country": row.country, "impact": row.impact,
        "event_time": row.event_time.isoformat(), "consensus": row.consensus,
        "symbols": row.symbols,
    })
    return {"id": row.id, "deliveries": [d.delivery_id for d in deliveries]}


# --- alert rules (§16.3) ------------------------------------------------------

class AlertRuleIn(BaseModel):
    name: str
    kind: str = "calendar"
    match: dict = Field(default_factory=dict)
    classification: str = "warning"
    channels: list[str] = Field(default_factory=lambda: ["inapp"])
    cooldown_s: int = 0


@router.post("/alert-rules", status_code=201)
def create_alert_rule(body: AlertRuleIn, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict:
    rule = AlertRule(user_id=user.id, **body.model_dump())
    db.add(rule)
    db.commit()
    return {"id": rule.id}


@router.get("/alert-rules")
def list_alert_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = list(db.scalars(select(AlertRule).where(AlertRule.user_id == user.id)))
    return [{"id": r.id, "name": r.name, "kind": r.kind, "match": r.match,
             "classification": r.classification, "channels": r.channels,
             "enabled": r.enabled} for r in rows]


# --- the user's alert stream + ledger (§57) -----------------------------------

@router.get("/alerts/stream")
async def stream_alerts(user: User = Depends(get_current_user)) -> StreamingResponse:
    """The logged-in user's live alert feed — in-app channel delivery."""

    async def gen() -> AsyncIterator[str]:
        bus = get_bus()
        async with bus.subscribe(f"alerts:user:{user.id}", replay=True) as nxt:
            yield ": connected\n\n"
            while True:
                payload = nxt()
                if payload is None:
                    await asyncio.sleep(0.2)
                    yield ": ping\n\n"
                    continue
                yield f"data: {json.dumps(payload, default=str)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/alerts/ledger")
def alert_ledger(cursor: int = Query(default=0, ge=0), limit: int = Query(default=50, le=200),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """§57.3's delivery ledger: every attempt recorded, so an alert the user
    disputes is answered from the record."""
    stmt = (select(AlertDelivery).where(AlertDelivery.user_id == user.id, AlertDelivery.id > cursor)
            .order_by(AlertDelivery.id).limit(limit))
    rows = list(db.scalars(stmt))
    return {
        "deliveries": [
            {"id": r.id, "subject": r.subject, "classification": r.classification,
             "message": r.message, "state": r.state, "attempts": r.attempts,
             "channels": r.channels, "created_at": r.created_at.isoformat(),
             "acknowledged_at": r.acknowledged_at.isoformat() if r.acknowledged_at else None}
            for r in rows
        ],
        "next_cursor": rows[-1].id if len(rows) == limit else None,
    }


@router.post("/alerts/{delivery_id}/ack")
def acknowledge_alert(delivery_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict:
    row = db.get(AlertDelivery, delivery_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "delivery not found")
    return {"ok": get_alert_engine().acknowledge(db, delivery_id)}
