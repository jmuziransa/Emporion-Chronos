"""Dependencies: DB/app handles + dual auth (JWT user tier / X-API-Key ops tier)."""
from __future__ import annotations

import hashlib
import sqlite3
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, WebSocket

from .database import Database
from .security import decode_access_token


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_bus(request: Request):
    return request.app.state.bus


def get_brokers(request: Request) -> dict:
    return request.app.state.brokers


def get_engine(request: Request):
    """The EngineHub (all engines).  app.state.engine is the hub."""
    return request.app.state.engines


def get_engines(request: Request):
    return request.app.state.engines


def _user_from_jwt(token: str, db: Database) -> sqlite3.Row | None:
    payload = decode_access_token(token)
    if not payload:
        return None
    user = db.one("SELECT * FROM users WHERE id=?", (payload["sub"],))
    if user is None or not user["is_active"]:
        return None
    return user


def _user_from_api_key(key: str, db: Database) -> sqlite3.Row | None:
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    row = db.one("SELECT user_id FROM api_keys WHERE key_hash=?", (key_hash,))
    if not row:
        return None
    return db.one("SELECT * FROM users WHERE id=?", (row["user_id"],))


def resolve_user(request: Request) -> sqlite3.Row | None:
    """Optional auth resolution for middleware (None when unauthenticated)."""
    db: Database = request.app.state.db
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        user = _user_from_jwt(auth.split(" ", 1)[1], db)
        if user:
            return user
    api_key = request.headers.get("x-api-key")
    if api_key:
        return _user_from_api_key(api_key, db)
    return None


async def get_current_user(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> sqlite3.Row:
    db: Database = request.app.state.db
    if authorization and authorization.lower().startswith("bearer "):
        user = _user_from_jwt(authorization.split(" ", 1)[1], db)
        if user:
            return user
    if x_api_key:
        user = _user_from_api_key(x_api_key, db)
        if user:
            return user
    raise HTTPException(status_code=401, detail="Not authenticated")


def require_role(*roles: str):
    async def checker(user: Annotated[sqlite3.Row, Depends(get_current_user)]) -> sqlite3.Row:
        if roles and user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Forbidden")
        return user
    return checker


async def ws_user(websocket: WebSocket) -> sqlite3.Row | None:
    """Authenticate a WS connection via ?ticket= (one-time) or ?token= (JWT)."""
    from .security import redeem_ws_ticket

    db: Database = websocket.app.state.db
    ticket = websocket.query_params.get("ticket")
    token = websocket.query_params.get("token")
    if ticket:
        user_id = redeem_ws_ticket(ticket)
        if user_id:
            user = db.one("SELECT * FROM users WHERE id=?", (user_id,))
            if user and user["is_active"]:
                return user
    if token:
        user = _user_from_jwt(token, db)
        if user:
            return user
    return None
