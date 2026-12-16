"""Copier log streaming — Plan §8.4.

copier_logs already records every planner decision; this exposes them: a REST
endpoint with cursor pagination plus a live tail (Server-Sent Events) on the
event bus, and filtering by copier and severity. "This is the feature that
makes the other options observable: when a filter skips a trade, the user
sees why, immediately."
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.events import get_bus
from ..models.copying import CopierLog, CopyGroup
from ..models.identity import User
from .deps import get_current_user

router = APIRouter(prefix="/api/copiers", tags=["copier-logs"])

_LEVELS = {"debug": 0, "info": 1, "skip": 2, "warn": 3, "error": 4, "halt": 5}


@router.get("/groups/{group_id}/logs")
def list_logs(group_id: int, cursor: int = Query(default=0, ge=0), limit: int = Query(default=100, le=500),
              level: str | None = None, leg_id: int | None = None,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Cursor pagination over the group's planner decisions, newest-last.
    `level` filters by severity (skip | info | warn | error | halt)."""
    group = db.get(CopyGroup, group_id)
    if group is None or group.owner_id != user.id:
        from fastapi import HTTPException

        raise HTTPException(404, "copy group not found")

    stmt = select(CopierLog).where(CopierLog.group_id == group_id, CopierLog.id > cursor)
    if leg_id is not None:
        stmt = stmt.where(CopierLog.leg_id == leg_id)
    if level is not None:
        floor = _LEVELS.get(level, 0)
        stmt = stmt.where(CopierLog.level.in_([k for k, v in _LEVELS.items() if v >= floor]))
    stmt = stmt.order_by(CopierLog.id).limit(limit)
    rows = list(db.scalars(stmt))
    return {
        "logs": [
            {
                "id": r.id, "ts": r.ts.isoformat(), "level": r.level, "event": r.event,
                "reason": r.reason, "leg_id": r.leg_id, "payload": r.payload,
            }
            for r in rows
        ],
        "next_cursor": rows[-1].id if len(rows) == limit else None,
    }


@router.get("/groups/{group_id}/logs/stream")
async def stream_logs(group_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> StreamingResponse:
    """SSE live tail on the event bus — planner decisions as they happen."""
    group = db.get(CopyGroup, group_id)
    if group is None or group.owner_id != user.id:
        from fastapi import HTTPException

        raise HTTPException(404, "copy group not found")

    async def gen() -> AsyncIterator[str]:
        bus = get_bus()
        async with bus.subscribe(f"copier.logs.{group_id}") as nxt:
            # keepalive comments keep proxies from closing the stream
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
