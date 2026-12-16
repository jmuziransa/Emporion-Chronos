"""§8.4 — copier log streaming: cursor pagination on the REST endpoint and
the SSE live tail; plus the calendar ingest API (§6) end to end.

The SSE tests use httpx.AsyncClient + ASGITransport — a real streaming
client. (Starlette's TestClient blocks on infinite SSE streams, which the
terminal's real browser client never does.)
"""

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.engines.copying import plan_group
from app.main import app

from conftest import LEADER_TRADE


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_copier_logs_cursor_pagination(client, auth, db, group):
    leg = group.legs[0]
    leg.filters = {"symbols": {"allow": [], "deny": ["EURUSD"], "map": {}},
                   "magic": {"allow": [], "deny": []},
                   "comments": {"allow": [], "deny": []}, "direction": "same"}
    db.commit()
    for _ in range(3):
        plan_group(db, group=group, trade=dict(LEADER_TRADE))  # all skipped -> logged
    db.commit()

    page = client.get(f"/api/copiers/groups/{group.id}/logs?limit=2", headers=auth).json()
    assert len(page["logs"]) == 2
    assert page["next_cursor"] is not None
    assert page["logs"][0]["level"] == "skip" and "denied" in page["logs"][0]["reason"]

    page2 = client.get(
        f"/api/copiers/groups/{group.id}/logs?limit=2&cursor={page['next_cursor']}", headers=auth
    ).json()
    assert page2["logs"][0]["id"] > page["logs"][-1]["id"]


def test_copier_logs_level_filter(client, auth, db, group):
    plan_group(db, group=group, trade=dict(LEADER_TRADE))  # applied, level info
    db.commit()
    page = client.get(f"/api/copiers/groups/{group.id}/logs?level=skip", headers=auth).json()
    assert page["logs"] == []  # info events are below the skip floor


@pytest.mark.asyncio
async def test_copier_log_sse_stream(db, user, group):
    """§8.4's live tail: a planner decision lands on the stream as it happens.
    Runs against a real uvicorn server (ASGI test transports buffer SSE bodies)."""
    import socket
    import threading
    import uvicorn

    from app.core.security import create_access_token

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started

    token = create_access_token(user.id)
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as ac:
            async def read_stream() -> str | None:
                async with ac.stream(
                    "GET", f"/api/copiers/groups/{group.id}/logs/stream",
                    headers={"Authorization": f"Bearer {token}"},
                ) as resp:
                    assert resp.status_code == 200
                    async for line in resp.aiter_lines():
                        if line.startswith("data:"):
                            return line[5:].strip()
                return None

            reader = asyncio.create_task(read_stream())
            await asyncio.sleep(0.5)  # let the stream connect + subscribe
            plan_group(db, group=group, trade=dict(LEADER_TRADE))
            db.commit()
            data = await asyncio.wait_for(reader, timeout=5.0)
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)

    assert data is not None
    payload = json.loads(data)
    assert payload["event"] == "applied"


@pytest.mark.asyncio
async def test_alert_stream_sse(db, user):
    """§57: the logged-in user's live alert feed — the Phase 0 gate's
    delivery surface, end to end through a real server."""
    import socket
    import threading
    import uvicorn

    from app.core.security import create_access_token
    from app.models.news import AlertRule

    db.add(AlertRule(user_id=user.id, name="fomc", kind="calendar",
                     match={"impacts": ["high"]}, classification="critical"))
    db.commit()
    token = create_access_token(user.id)

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started

    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as ac:
            async def read_stream() -> str | None:
                async with ac.stream(
                    "GET", "/api/news/alerts/stream",
                    headers={"Authorization": f"Bearer {token}"},
                ) as resp:
                    assert resp.status_code == 200
                    async for line in resp.aiter_lines():
                        if line.startswith("data:"):
                            return line[5:].strip()
                return None

            reader = asyncio.create_task(read_stream())
            await asyncio.sleep(0.5)
            resp = await ac.post("/api/news/calendar", headers={"Authorization": f"Bearer {token}"},
                                 json={"event_type": "FOMC Rate Decision", "country": "USD",
                                       "impact": "high", "event_time": "2026-12-16T19:00:00Z"})
            assert resp.status_code == 201
            data = await asyncio.wait_for(reader, timeout=5.0)
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)

    assert data is not None
    payload = json.loads(data)
    assert "FOMC" in payload["message"]


def test_calendar_ingest_fires_alert_path(client, auth, db, user):
    from app.models.news import AlertRule

    db.add(AlertRule(user_id=user.id, name="nfp", kind="calendar",
                     match={"impacts": ["high"]}, classification="critical"))
    db.commit()
    resp = client.post("/api/news/calendar", headers=auth, json={
        "event_type": "Non-Farm Payrolls", "country": "USD", "impact": "high",
        "event_time": "2026-12-16T13:30:00Z", "symbols": ["EURUSD"],
    })
    assert resp.status_code == 201
    assert len(resp.json()["deliveries"]) == 1

    ledger = client.get("/api/news/alerts/ledger", headers=auth).json()
    assert ledger["deliveries"][0]["state"] == "sent"

    cal = client.get("/api/news/calendar?impact=high", headers=auth).json()
    assert cal and cal[0]["event_type"] == "Non-Farm Payrolls"
