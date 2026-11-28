"""Events router — polling feed + live WebSocket."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from ..deps import get_bus, get_current_user, get_db, ws_user
from ..events import EventBus

router = APIRouter(tags=["events"])


@router.get("/events/recent")
async def recent_events(user: Annotated[dict, Depends(get_current_user)],
                        bus: Annotated[EventBus, Depends(get_bus)],
                        since_id: int = 0, limit: int = 100):
    return {"events": bus.recent(user["id"], since_id, limit)}


@router.websocket("/events/ws")
async def events_ws(websocket: WebSocket):
    user = await ws_user(websocket)
    if user is None:
        await websocket.close(code=4401, reason="unauthorized")
        return
    bus: EventBus = websocket.app.state.bus
    await bus.connect(user["id"], websocket)
    try:
        while True:
            # client pings keep the socket alive; anything received is ignored
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        bus.disconnect(user["id"], websocket)
