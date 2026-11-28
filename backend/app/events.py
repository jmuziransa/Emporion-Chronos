"""Event bus: persists events and fans them out to per-user WebSocket rooms."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket

from .database import Database, now


class EventBus:
    def __init__(self, db: Database):
        self.db = db
        self._rooms: dict[str, set[WebSocket]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    # --- persistence ---
    def emit(self, user_id: str | None, type_: str, payload: dict[str, Any]) -> dict:
        evt = {
            "type": type_,
            "payload": payload,
            "user_id": user_id,
            "created_at": now(),
        }
        cur = self.db.execute(
            "INSERT INTO events(user_id,type,payload,created_at) VALUES(?,?,?,?)",
            (user_id, type_, json.dumps(payload, default=str), evt["created_at"]),
        )
        evt["id"] = cur.lastrowid
        self._broadcast(user_id, evt)
        return evt

    def recent(self, user_id: str, since_id: int = 0, limit: int = 100) -> list[dict]:
        rows = self.db.query(
            "SELECT * FROM events WHERE (user_id=? OR user_id IS NULL) AND id>? "
            "ORDER BY id DESC LIMIT ?",
            (user_id, since_id, limit),
        )
        out = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "type": r["type"],
                    "payload": json.loads(r["payload"]),
                    "created_at": r["created_at"],
                }
            )
        return out

    # --- websocket rooms ---
    async def connect(self, user_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._rooms.setdefault(user_id, set()).add(ws)

    def disconnect(self, user_id: str, ws: WebSocket) -> None:
        room = self._rooms.get(user_id)
        if room:
            room.discard(ws)
            if not room:
                self._rooms.pop(user_id, None)

    def _broadcast(self, user_id: str | None, evt: dict) -> None:
        if not user_id or not self._loop:
            return
        data = json.dumps({"id": evt["id"], "type": evt["type"], "payload": evt["payload"],
                           "created_at": evt["created_at"]})
        for ws in list(self._rooms.get(user_id, ())):
            try:
                asyncio.run_coroutine_threadsafe(ws.send_text(data), self._loop)
            except Exception:  # noqa: BLE001 — best-effort fan-out
                self.disconnect(user_id, ws)
