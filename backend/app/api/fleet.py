"""The fleet API (Plan §15) — machines, terminals, links, symbol caches,
and the bridge endpoint itself.

The EA inside the user's MT5 terminal connects IN to /bridge/ws with its
terminal token; the platform never opens anything toward the user's
network (that is the bridge's whole shape, D16). On hello the terminal is
identified, its machine fingerprint updates, and every message after
that rides the hub: order commands out, acks/reports/ticks in."""

from __future__ import annotations

import hashlib
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..bridge.hub import get_bridge_hub
from ..core.db import get_db
from ..models.fleet import Machine, MT5Server, SymbolCache, Terminal
from ..models.identity import User
from ..models.trading import Account, Venue
from .deps import get_current_user

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


# -- machines and terminals ------------------------------------------------

class MachineCreate(BaseModel):
    name: str
    fingerprint: str
    agent_version: str = ""


class TerminalCreate(BaseModel):
    machine_id: int
    server: str                     # the MT5 server name exactly as the terminal reports it
    login: str
    label: str | None = None
    environment: str = "demo"       # §44.9: demo | live, surfaced not buried


class LinkRequest(BaseModel):
    account_id: int


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _own_terminal(db: Session, user: User, terminal_id: int) -> Terminal:
    terminal = db.get(Terminal, terminal_id)
    if terminal is None:
        raise HTTPException(404, "terminal not found")
    machine = db.get(Machine, terminal.machine_id)
    if machine is None or machine.owner_id != user.id:
        raise HTTPException(404, "terminal not found")
    return terminal


def _ensure_mt5_venue(db: Session) -> Venue:
    venue = db.scalars(select(Venue).where(Venue.slug == "mt5")).first()
    if venue is None:
        venue = Venue(slug="mt5", name="MetaTrader 5", kind="mt5",
                      auth_model="token", paper_default=False)
        db.add(venue)
        db.flush()
    return venue


@router.post("/machines", status_code=201)
def upsert_machine(body: MachineCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    """Machines register themselves by fingerprint — the EA's machine id is
    stable, so the second hello is an update, not a duplicate."""
    machine = db.scalars(select(Machine).where(
        Machine.owner_id == user.id, Machine.fingerprint == body.fingerprint)).first()
    if machine is None:
        machine = Machine(owner_id=user.id, name=body.name, fingerprint=body.fingerprint)
        db.add(machine)
    machine.name = body.name
    machine.agent_version = body.agent_version
    db.commit()
    return {"machine_id": machine.id, "name": machine.name}


@router.get("/machines")
def list_machines(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Machine).where(Machine.owner_id == user.id)).all()
    return [{"id": m.id, "name": m.name, "fingerprint": m.fingerprint,
             "agent_version": m.agent_version,
             "last_seen": m.last_seen.isoformat()} for m in rows]


@router.post("/terminals", status_code=201)
def create_terminal(body: TerminalCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    """Create a terminal entry; the token is returned ONCE — only its hash is
    stored. Paste it into the EA's input; it authenticates the bridge."""
    machine = db.get(Machine, body.machine_id)
    if machine is None or machine.owner_id != user.id:
        raise HTTPException(404, "machine not found")
    server = db.scalars(select(MT5Server).where(MT5Server.name == body.server)).first()
    if server is None:
        server = MT5Server(name=body.server)
        db.add(server)
        db.flush()
    _ensure_mt5_venue(db)     # the first terminal brings the mt5 venue with it
    existing = db.scalars(select(Terminal).where(
        Terminal.machine_id == machine.id, Terminal.server_id == server.id,
        Terminal.login == body.login)).first()
    if existing is not None:
        raise HTTPException(422, "this machine/server/login terminal already exists")
    token = secrets.token_urlsafe(32)
    terminal = Terminal(machine_id=machine.id, server_id=server.id, login=body.login,
                        label=body.label, environment=body.environment,
                        token_hash=_hash_token(token))
    db.add(terminal)
    db.commit()
    return {"terminal_id": terminal.id, "token": token,
            "server": server.name, "environment": body.environment,
            "note": "the token is shown once — store it now"}


@router.get("/terminals")
def list_terminals(user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    hub = get_bridge_hub()
    out = []
    machines = {m.id: m for m in db.scalars(
        select(Machine).where(Machine.owner_id == user.id))}
    rows = db.scalars(select(Terminal).where(
        Terminal.machine_id.in_(list(machines)))).all() if machines else []
    for t in rows:
        server = db.get(MT5Server, t.server_id)
        out.append({
            "id": t.id, "label": t.label, "login": t.login,
            "machine": machines[t.machine_id].name,
            "server": server.name if server else None,
            "environment": t.environment,
            "account_id": t.account_id,
            "state": t.state,
            "online": hub.is_online(t.id),       # live from the bridge hub
            "last_seen": t.last_seen.isoformat() if t.last_seen else None,
        })
    return out


@router.post("/terminals/{terminal_id}/link")
def link_terminal(terminal_id: int, body: LinkRequest,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """§46: the terminal IS the account. Linking binds this terminal to a
    platform account on the mt5 venue — the account the relay names when
    an intent is placed."""
    terminal = _own_terminal(db, user, terminal_id)
    account = db.get(Account, body.account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(404, "account not found")
    venue = db.get(Venue, account.venue_id)
    if venue is None or venue.slug != "mt5":
        raise HTTPException(422, "link an account on the mt5 venue (the terminal is the transport)")
    terminal.account_id = account.id
    terminal.state = "linked"
    db.commit()
    return {"terminal_id": terminal.id, "account_id": account.id, "state": "linked"}


@router.get("/terminals/{terminal_id}/symbols")
def terminal_symbols(terminal_id: int, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """§45.3: the terminal's own symbol report — contract sizes, volume
    steps, the mt5 <-> platform mapping. The EA is the only writer."""
    _own_terminal(db, user, terminal_id)
    rows = db.scalars(select(SymbolCache).where(
        SymbolCache.terminal_id == terminal_id)).all()
    return [{"mt5_symbol": r.mt5_symbol, "platform_symbol": r.platform_symbol,
             "contract_size": r.contract_size, "volume_min": r.volume_min,
             "volume_step": r.volume_step, "volume_max": r.volume_max,
             "digits": r.digits, "trade_allowed": r.trade_allowed} for r in rows]


# -- the bridge endpoint (D16: WebSocket + JSON) ------------------------------

@router.websocket("/bridge/ws")
async def bridge_ws(websocket: WebSocket) -> None:
    """The terminal fleet's front door. The EA says hello with its terminal
    id + token; a bad token closes the socket with a reason. After the
    handshake every frame rides the hub — order commands out, acks and
    reports in — until the terminal disconnects (the hub notes it; the EA
    reconnects with backoff, which the protocol makes cheap)."""
    from ..core.db import SessionLocal

    await websocket.accept()
    try:
        hello = await websocket.receive_json()
    except Exception:
        await websocket.close(code=4400)
        return
    if hello.get("type") != "hello" or "terminal_id" not in hello:
        await websocket.send_json({"type": "err", "error": "expected a hello"})
        await websocket.close(code=4400)
        return

    db = SessionLocal()
    hub = get_bridge_hub()
    try:
        terminal = db.get(Terminal, int(hello.get("terminal_id", 0)))
        token = str(hello.get("token") or "")
        if terminal is None or terminal.token_hash != _hash_token(token):
            await websocket.send_json({"type": "err", "error": "unknown terminal or bad token"})
            await websocket.close(code=4401)
            return

        # the machine report rides the hello (§15: discovery, not typing)
        from ..models.identity import utcnow

        machine = db.get(Machine, terminal.machine_id)
        machine_info = hello.get("machine") or {}
        if machine is not None and machine_info:
            machine.agent_version = str(machine_info.get("agent_version") or "")
            machine.last_seen = utcnow()
        terminal.last_seen = utcnow()
        db.commit()

        hub.attach(terminal.id, websocket)
        await websocket.send_json({"type": "hello_ok",
                                   "heartbeat_s": terminal.heartbeat_s,
                                   "watch": hub.session(terminal.id).watch})
        try:
            while True:
                payload = await websocket.receive_json()
                if payload.get("type") == "symbols":
                    _persist_symbols(db, terminal.id, payload.get("symbols") or [])
                reply = await hub.handle_message(terminal.id, payload)
                if reply is not None:
                    await websocket.send_json(reply)
        finally:
            hub.detach(terminal.id)
    except WebSocketDisconnect:
        hub.detach(int(hello.get("terminal_id", 0)))
    finally:
        db.close()


def _persist_symbols(db: Session, terminal_id: int, symbols: list[dict[str, Any]]) -> None:
    """The terminal's symbol report becomes the SymbolCache — §45.3's
    mapping profile, written only by the EA."""
    for row in symbols:
        mt5_symbol = str(row.get("mt5_symbol") or "")
        if not mt5_symbol:
            continue
        cached = db.scalars(select(SymbolCache).where(
            SymbolCache.terminal_id == terminal_id,
            SymbolCache.mt5_symbol == mt5_symbol)).first()
        if cached is None:
            cached = SymbolCache(terminal_id=terminal_id, mt5_symbol=mt5_symbol)
            db.add(cached)
        cached.platform_symbol = str(row.get("platform_symbol") or "")
        cached.contract_size = float(row.get("contract_size", 100_000.0))
        cached.volume_min = float(row.get("volume_min", 0.01))
        cached.volume_step = float(row.get("volume_step", 0.01))
        cached.volume_max = float(row.get("volume_max", 100.0))
        cached.digits = int(row.get("digits", 5))
        cached.trade_allowed = bool(row.get("trade_allowed", True))
    db.commit()
