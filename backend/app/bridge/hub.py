"""The bridge hub (Plan §15, D16) — the platform's side of every terminal
connection.

Each connected EA holds one WebSocket; the hub owns the per-terminal
connection registry, the command/response correlation (cmd_id -> ref),
and the last-known terminal state (symbols, watch list). Commands from
the relay are sync-in, sync-out: `send_and_wait` blocks the calling
thread for at most the timeout while the async reader resolves it — the
relay's per-account serialization still holds, and a slow terminal never
blocks another account's order (§45.14).

The hub is in-memory by design: a hub restart costs the EA a reconnect,
which costs one session resume — terminals are the durable state (§24.1
posture: the record lives in the tables and at the venues)."""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 10.0


class _Pending:
    __slots__ = ("event", "result")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.result: dict[str, Any] = {"ok": False, "error": "no response",
                                       "normalized": "unknown"}


class TerminalSession:
    """One connected terminal: its socket, its symbols, its watch list."""

    def __init__(self, terminal_id: int, websocket) -> None:
        self.terminal_id = terminal_id
        self.websocket = websocket
        self.symbols: dict[str, dict[str, Any]] = {}   # mt5_symbol -> row
        self.watch: list[str] = []
        self.last_seen: str | None = None


class BridgeHub:
    def __init__(self) -> None:
        self._sessions: dict[int, TerminalSession] = {}
        self._pending: dict[str, _Pending] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    # -- lifecycle ---------------------------------------------------------

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def attach(self, terminal_id: int, websocket) -> TerminalSession:
        session = TerminalSession(terminal_id, websocket)
        with self._lock:
            self._sessions[terminal_id] = session
        return session

    def detach(self, terminal_id: int) -> None:
        with self._lock:
            self._sessions.pop(terminal_id, None)

    def is_online(self, terminal_id: int) -> bool:
        with self._lock:
            return terminal_id in self._sessions

    def session(self, terminal_id: int) -> TerminalSession | None:
        with self._lock:
            return self._sessions.get(terminal_id)

    def online_terminals(self) -> list[int]:
        with self._lock:
            return list(self._sessions)

    # -- the command path (sync caller -> async socket) ----------------------

    def send_and_wait(self, terminal_id: int, payload: dict[str, Any],
                      timeout_s: float = DEFAULT_TIMEOUT_S) -> dict[str, Any]:
        """Send one command and block for its response (matched by ref).
        The relay calls this from its serialized per-account path."""
        cmd_id = uuid.uuid4().hex[:16]
        pending = _Pending()
        self._pending[cmd_id] = pending
        try:
            self.send(terminal_id, {**payload, "cmd_id": cmd_id})
        except Exception as exc:
            self._pending.pop(cmd_id, None)
            return {"ok": False, "error": f"terminal offline: {exc}", "normalized": "unknown"}
        if not pending.event.wait(timeout_s):
            self._pending.pop(cmd_id, None)
            return {"ok": False, "error": "terminal did not answer in time",
                    "normalized": "rate-limited"}   # §44.7: a slow venue IS load
        return dict(pending.result)

    def send(self, terminal_id: int, payload: dict[str, Any]) -> None:
        """Fire one message at the terminal (no response expected)."""
        session = self.session(terminal_id)
        if session is None:
            raise ConnectionError(f"terminal {terminal_id} is not connected")
        if self._loop is None:
            raise RuntimeError("hub loop not bound")
        future = asyncio.run_coroutine_threadsafe(
            session.websocket.send_json(payload), self._loop)
        future.result(timeout=5.0)

    # -- the reader's dispatch (async context) --------------------------------

    async def handle_message(self, terminal_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Route one inbound frame. Returns the reply to send back (or
        None). Command responses resolve their waiters; reports refresh
        the session state; ticks go to the bus for the ingestion plane."""
        from ..core.events import get_bus

        mtype = str(payload.get("type") or "")
        session = self.session(terminal_id)
        if session is None:  # pragma: no cover - detach raced the reader
            return {"type": "err", "error": "not attached"}

        if mtype == "order_ack" or "ref" in payload:
            cmd_id = str(payload.get("ref") or "")
            pending = self._pending.get(cmd_id)
            if pending is not None:
                pending.result = dict(payload)
                pending.event.set()
            return None

        if mtype == "symbols":
            rows = payload.get("symbols") or []
            session.symbols = {str(r.get("mt5_symbol")): dict(r) for r in rows}
            get_bus().publish_sync(f"bridge.terminal.{terminal_id}.symbols",
                                   {"terminal_id": terminal_id, "count": len(rows)})
            return None

        if mtype == "positions":
            session.last_seen = payload.get("ts")
            get_bus().publish_sync(f"bridge.terminal.{terminal_id}.positions",
                                   {"terminal_id": terminal_id,
                                    "positions": payload.get("positions", [])})
            return None

        if mtype == "tick":
            get_bus().publish_sync(f"bridge.terminal.{terminal_id}.tick", {
                "terminal_id": terminal_id,
                "symbol": payload.get("mt5_symbol"), "bid": payload.get("bid"),
                "ask": payload.get("ask"), "ts_ms": payload.get("ts_ms"),
            })
            return None

        if mtype == "heartbeat":
            return None

        return {"type": "err", "error": f"unknown message type {mtype!r}"}

    # -- symbol mapping (§45.3) -----------------------------------------------

    def mt5_symbol_for(self, terminal_id: int, platform_symbol: str) -> str | None:
        session = self.session(terminal_id)
        if session is None:
            return None
        for mt5_symbol, row in session.symbols.items():
            if row.get("platform_symbol") == platform_symbol:
                return mt5_symbol
        return None

    def platform_symbol_for(self, terminal_id: int, mt5_symbol: str) -> str | None:
        session = self.session(terminal_id)
        if session is None:
            return None
        row = session.symbols.get(mt5_symbol)
        return row.get("platform_symbol") if row else None


_HUB: BridgeHub | None = None


def get_bridge_hub() -> BridgeHub:
    global _HUB
    if _HUB is None:
        _HUB = BridgeHub()
    return _HUB


def reset_bridge_hub() -> BridgeHub:
    """Test isolation: a fresh hub per test (sessions hold sockets)."""
    global _HUB
    _HUB = BridgeHub()
    return _HUB
