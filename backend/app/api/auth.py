"""Auth router — register / login / refresh / me / ws-ticket / api-keys."""
from __future__ import annotations

import hashlib
import secrets
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
import sqlite3

from ..database import Database, new_id, now
from ..deps import get_bus, get_db, get_current_user, require_role
from ..events import EventBus
from ..schemas import LoginIn, RefreshIn, RegisterIn
from ..security import (
    api_key_hash,
    create_access_token,
    hash_password,
    issue_ws_ticket,
    new_api_key,
    verify_password,
)
from ..config import settings

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(u: sqlite3.Row) -> dict:
    return {"id": u["id"], "email": u["email"], "role": u["role"], "created_at": u["created_at"]}


def _issue_pair(db: Database, user: sqlite3.Row) -> dict:
    access = create_access_token(user["id"], user["role"])
    refresh = f"rt_{secrets.token_urlsafe(32)}"
    db.execute(
        "INSERT INTO refresh_tokens(id,user_id,token_hash,expires_at,created_at) VALUES(?,?,?,?,?)",
        (new_id(), user["id"], hashlib.sha256(refresh.encode()).hexdigest(),
         time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 7 * 86400)), now()),
    )
    return {"access_token": access, "refresh_token": refresh,
            "token_type": "bearer", "user": _user_out(user)}


@router.post("/register", status_code=201)
async def register(body: RegisterIn,
                   db: Annotated[Database, Depends(get_db)],
                   bus: Annotated[EventBus, Depends(get_bus)]):
    if db.one("SELECT 1 FROM users WHERE email=?", (body.email.lower(),)):
        raise HTTPException(409, "email already registered")
    # first registered user becomes admin; everyone else 'user' (role param ignored)
    is_first = db.one("SELECT 1 FROM users LIMIT 1") is None
    role = "admin" if is_first else (body.role if body.role in ("user", "lead_trader") else "user")
    uid = new_id()
    db.execute(
        "INSERT INTO users(id,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
        (uid, body.email.lower(), hash_password(body.password), role, now()),
    )
    user = db.one("SELECT * FROM users WHERE id=?", (uid,))
    bus.emit(uid, "user.registered", {"email": user["email"], "role": role})
    return _issue_pair(db, user)


@router.post("/login")
async def login(body: LoginIn, db: Annotated[Database, Depends(get_db)]):
    user = db.one("SELECT * FROM users WHERE email=?", (body.email.lower(),))
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "invalid email or password")
    if not user["is_active"]:
        raise HTTPException(403, "account disabled")
    return _issue_pair(db, user)


@router.post("/refresh")
async def refresh(body: RefreshIn, db: Annotated[Database, Depends(get_db)]):
    h = hashlib.sha256(body.refresh_token.encode()).hexdigest()
    row = db.one("SELECT * FROM refresh_tokens WHERE token_hash=?", (h,))
    if not row or row["revoked"] or row["expires_at"] < now():
        raise HTTPException(401, "invalid or expired refresh token")
    user = db.one("SELECT * FROM users WHERE id=?", (row["user_id"],))
    if not user or not user["is_active"]:
        raise HTTPException(401, "user disabled")
    # rotation: revoke old, issue new pair
    db.execute("UPDATE refresh_tokens SET revoked=1 WHERE id=?", (row["id"],))
    return _issue_pair(db, user)


@router.get("/me")
async def me(user: Annotated[sqlite3.Row, Depends(get_current_user)]):
    return _user_out(user)


@router.post("/ws-ticket")
async def ws_ticket(user: Annotated[sqlite3.Row, Depends(get_current_user)]):
    return {"ticket": issue_ws_ticket(user["id"]), "ttl_sec": 60}


@router.post("/api-keys", status_code=201)
async def create_key(body: dict,
                     user: Annotated[sqlite3.Row, Depends(require_role("admin"))],
                     db: Annotated[Database, Depends(get_db)]):
    label = str(body.get("label", "ops"))[:64]
    kid, full_key = new_api_key()
    db.execute("INSERT INTO api_keys(id,user_id,key_hash,label,created_at) VALUES(?,?,?,?,?)",
               (new_id(), user["id"], api_key_hash(full_key), label, now()))
    return {"key": full_key, "label": label,
            "note": "store this key now — it is not retrievable later"}
