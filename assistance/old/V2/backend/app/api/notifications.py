"""Notifications router — channels CRUD, test sends, outbox.

Channel CRUD is table-backed; the actual send (test) goes through the
notifications engine — 503 when it failed to load.  All demo/beta channels
carry empty config `{}` → messages land in the outbox as ``not_configured``
(simulated) and never crash.
"""
from __future__ import annotations

import inspect

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..database import Database, new_id, now
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])

KINDS = ("email", "telegram", "discord", "webhook")
_UNSET = object()


async def _call(engine, names: tuple[str, ...], *args, **kwargs):
    """First-callable dispatch — sibling engines land in parallel, so try the
    contract method names in order; awaits async engine methods transparently."""
    for name in names:
        fn = getattr(engine, name, None)
        if callable(fn):
            try:
                result = fn(*args, **kwargs)
            except TypeError:
                continue          # signature mismatch — try the next contract name
            if inspect.isawaitable(result):
                result = await result
            return result
    return _UNSET


def _unavailable() -> JSONResponse:
    return JSONResponse({"ok": False, "error": "engine not available"},
                        status_code=503)


def _row_out(row) -> dict:
    d = dict(row)
    d["config"] = Database.pj(d.get("config"), {})
    return d


def _get_channel(db: Database, user_id: str, channel_id: str):
    row = db.one("SELECT * FROM notification_channels WHERE id=? AND user_id=?",
                 (channel_id, user_id))
    if row is None:
        raise HTTPException(404, "channel not found")
    return row


class ChannelIn(BaseModel):
    kind: str
    label: str = Field(min_length=1, max_length=120)
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class ChannelPatch(BaseModel):
    label: str | None = None
    config: dict[str, Any] | None = None
    enabled: bool | None = None


@router.get("/channels")
async def list_channels(user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engines: Annotated[EngineHub, Depends(get_engines)],
                        kind: str | None = None):
    notifications = engines.notifications
    if notifications is not None:
        result = await _call(notifications, ("list_channels",), user["id"], kind)
        if isinstance(result, list):
            return {"ok": True, "channels": result, "total": len(result)}
    sql = "SELECT * FROM notification_channels WHERE user_id=?"
    params: list[Any] = [user["id"]]
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    sql += " ORDER BY created_at"
    rows = db.query(sql, params)
    return {"ok": True, "channels": [_row_out(r) for r in rows],
            "total": len(rows)}


@router.post("/channels", status_code=201)
async def create_channel(body: ChannelIn,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    if body.kind not in KINDS:
        raise HTTPException(422, f"kind must be one of {KINDS}")
    cid = new_id()
    db.execute(
        "INSERT INTO notification_channels(id,user_id,kind,label,config,enabled,"
        "created_at) VALUES(?,?,?,?,?,?,?)",
        (cid, user["id"], body.kind, body.label, db.j(body.config),
         1 if body.enabled else 0, now()),
    )
    return {"ok": True, "channel": _row_out(_get_channel(db, user["id"], cid))}


@router.patch("/channels/{channel_id}")
async def patch_channel(channel_id: str, body: ChannelPatch,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)]):
    _get_channel(db, user["id"], channel_id)
    sets, params = [], []
    if body.label is not None:
        sets.append("label=?"); params.append(body.label)
    if body.config is not None:
        sets.append("config=?"); params.append(db.j(body.config))
    if body.enabled is not None:
        sets.append("enabled=?"); params.append(1 if body.enabled else 0)
    if not sets:
        raise HTTPException(422, "nothing to update")
    params.append(channel_id)
    db.execute(
        f"UPDATE notification_channels SET {', '.join(sets)} WHERE id=? AND user_id=?",
        (*params, user["id"]))
    return {"ok": True, "channel": _row_out(_get_channel(db, user["id"], channel_id))}


@router.delete("/channels/{channel_id}")
async def delete_channel(channel_id: str,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    _get_channel(db, user["id"], channel_id)
    db.execute("DELETE FROM notification_channels WHERE id=?", (channel_id,))
    return {"ok": True, "deleted": channel_id}


class TestIn(BaseModel):
    kind: str | None = None
    subject: str = "Test notification"
    body: str = "Emporion-Chronos test message (simulated during beta)"


@router.post("/test")
async def test_send(body: TestIn,
                    user: Annotated[dict, Depends(get_current_user)],
                    engines: Annotated[EngineHub, Depends(get_engines)]):
    """Send a test message through the enabled channels (empty config →
    the outbox records ``not_configured`` instead of failing)."""
    notifications = engines.notifications
    if notifications is None:
        return _unavailable()
    result = await _call(notifications, ("send", "send_test", "test"),
                   user["id"], body.subject, body.body)
    if result is _UNSET:
        result = await _call(notifications, ("send", "send_test", "test"),
                       user_id=user["id"], subject=body.subject,
                       body=body.body, channels=[body.kind] if body.kind else None)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"sent": bool(result)}
    return {"ok": True, **out}


@router.get("/outbox")
async def outbox(user: Annotated[dict, Depends(get_current_user)],
                 db: Annotated[Database, Depends(get_db)],
                 engines: Annotated[EngineHub, Depends(get_engines)],
                 limit: int = 100, offset: int = 0):
    notifications = engines.notifications
    if notifications is not None:
        result = await _call(notifications, ("outbox",), user["id"], limit)
        if isinstance(result, list):
            return {"ok": True, "outbox": result, "total": len(result)}
    rows = db.query(
        "SELECT * FROM notification_outbox WHERE user_id=? "
        "ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (user["id"], limit, offset))
    out = []
    for r in rows:
        d = dict(r)
        d["meta"] = Database.pj(d.get("meta"), {})
        out.append(d)
    return {"ok": True, "outbox": out, "total": len(out)}
