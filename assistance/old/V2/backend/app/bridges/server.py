"""Chronos Bridge HTTP server — the MetaTrader-facing API.

``create_bridge_server(platform, db, bus)`` returns a FastAPI ``APIRouter``
mounted by ``main.py`` at ``/bridges/{mt5|mt4}/v1``.  The MetaTrader EA
(EmporionChronos.mq5 / .mq4) drives the whole protocol from its side:

    POST /hello   terminal announces itself        -> poll config
    POST /poll    terminal fetches pending commands (marked 'sent')
    POST /ack     terminal posts command results   -> bus event
    POST /events  terminal pushes account/positions/orders/deals/order_update
    GET  /health  liveness for the monitoring engine

All handlers are total: any exception is caught and answered with
``{"ok": false, "error": ...}`` — a broken terminal payload can never take
the platform down.

The DB/business logic lives in :class:`ChronosBridgeBackend` so the terminal
simulators (``bridges/mt5/simulator.py`` etc.) and unit tests reuse the exact
same code path as the HTTP router — no HTTP loopback needed.
"""
from __future__ import annotations

import contextlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Body, Header
from fastapi.responses import JSONResponse

from ..database import Database, new_id, now
from ..events import EventBus
from .common.protocol import (
    BROKER_PLATFORM,
    check_token,
    new_request_id,
    normalize_command,
    validate_command,
    validate_event,
)

log = logging.getLogger("emporion.bridges")

MAX_EVENTS_PER_POST = 200
MAX_META_DEALS = 200
HEALTH_WINDOW_SEC = 60


def _iso_cutoff(seconds: float) -> str:
    """ISO timestamp `seconds` ago — comparable (lexically) with now()."""
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat(timespec="seconds")


class ChronosBridgeBackend:
    """All bridge persistence/business logic (shared by router + simulator).

    Every method returns a JSON-safe dict and never raises.
    """

    def __init__(self, db: Database, bus: EventBus, settings_obj: Any = None):
        self.db = db
        self.bus = bus
        self.settings = settings_obj

    # ------------------------------------------------------------ settings
    def _poll_ms(self) -> int:
        return int(getattr(self.settings, "bridge_poll_ms", 250) or 250)

    # ------------------------------------------------------------ terminals
    def hello(self, platform: str, payload: dict[str, Any]) -> dict:
        """Upsert a terminal session (bridge_terminals) from a hello payload."""
        try:
            account_ref = str(payload.get("account_login") or payload.get("account_ref") or "")
            if not account_ref:
                return {"ok": False, "error": "account_login is required"}
            symbols = payload.get("symbols") or []
            if not isinstance(symbols, list):
                symbols = []
            row = self.db.one(
                "SELECT id, meta FROM bridge_terminals WHERE platform=? AND account_ref=?",
                (platform, account_ref),
            )
            meta: dict[str, Any] = {}
            if row:
                meta = Database.pj(row["meta"], {}) or {}
            meta["hello"] = {
                "broker": str(payload.get("broker", "")),
                "terminal_build": payload.get("terminal_build"),
                "timezone_utc_offset": payload.get("timezone_utc_offset"),
                "leverage": payload.get("leverage"),
                "platform": platform,
            }
            ts = now()
            if row:
                self.db.execute(
                    "UPDATE bridge_terminals SET broker=?, currency=?, leverage=?, symbols=?, "
                    "timezone_offset=?, meta=?, last_seen=? WHERE id=?",
                    (
                        str(payload.get("broker", "")),
                        str(payload.get("currency", "USD") or "USD"),
                        int(payload.get("leverage", 100) or 100),
                        Database.j(symbols[:500]),
                        int(payload.get("timezone_utc_offset", 0) or 0),
                        Database.j(meta), ts, row["id"],
                    ),
                )
            else:
                self.db.execute(
                    "INSERT INTO bridge_terminals(id, platform, account_ref, broker, currency, "
                    "leverage, symbols, timezone_offset, meta, last_seen, created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        new_id(), platform, account_ref,
                        str(payload.get("broker", "")),
                        str(payload.get("currency", "USD") or "USD"),
                        int(payload.get("leverage", 100) or 100),
                        Database.j(symbols[:500]),
                        int(payload.get("timezone_utc_offset", 0) or 0),
                        Database.j(meta), ts, ts,
                    ),
                )
            self.bus.emit(None, "bridge.event", {
                "platform": platform, "kind": "hello", "account_ref": account_ref,
                "broker": str(payload.get("broker", "")),
            })
            return {
                "ok": True,
                "poll_interval_ms": self._poll_ms(),
                "server_time": ts,
            }
        except Exception as exc:  # noqa: BLE001 — never raise
            log.exception("bridge hello failed")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _expire_stale(self, platform: str, account_ref: str) -> int:
        """Mark pending commands past their expires_at as expired."""
        n = 0
        rows = self.db.query(
            "SELECT id, command FROM bridge_commands "
            "WHERE platform=? AND account_ref=? AND status='pending'",
            (platform, account_ref),
        )
        cutoff = now()
        for row in rows:
            cmd = Database.pj(row["command"], {}) or {}
            exp = cmd.get("expires_at")
            if exp and str(exp) < cutoff:
                self.db.execute(
                    "UPDATE bridge_commands SET status='expired' WHERE id=?", (row["id"],)
                )
                n += 1
        return n

    # ------------------------------------------------------------ commands
    def enqueue(self, platform: str, account_ref: str, command: dict[str, Any]) -> dict:
        """Validate + store a BridgeCommand as pending.  Used by the clients
        (ChronosMT5Client / ChronosMT4Client) — the terminal picks it up on
        the next /poll."""
        try:
            account_ref = str(account_ref or "")
            if not account_ref:
                return {"ok": False, "error": "account_ref is required"}
            cmd = normalize_command(command)
            ok, errors = validate_command(cmd)
            if not ok:
                return {"ok": False, "error": "invalid command", "errors": errors}
            cmd_id = new_id()
            self.db.execute(
                "INSERT INTO bridge_commands(id, request_id, platform, account_ref, command, "
                "status, created_at) VALUES(?,?,?,?,?,'pending',?)",
                (cmd_id, cmd["request_id"], platform, account_ref, Database.j(cmd), now()),
            )
            return {"ok": True, "id": cmd_id, "request_id": cmd["request_id"]}
        except Exception as exc:  # noqa: BLE001
            log.exception("bridge enqueue failed")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def poll(self, platform: str, account_ref: str) -> dict:
        """Return pending commands for a terminal and mark them 'sent'."""
        try:
            account_ref = str(account_ref or "")
            if not account_ref:
                return {"ok": False, "error": "account_ref is required"}
            self._expire_stale(platform, account_ref)
            rows = self.db.query(
                "SELECT id, request_id, command FROM bridge_commands "
                "WHERE platform=? AND account_ref=? AND status='pending' "
                "ORDER BY created_at LIMIT 100",
                (platform, account_ref),
            )
            commands: list[dict[str, Any]] = []
            for row in rows:
                cmd = Database.pj(row["command"], {}) or {}
                cmd["id"] = row["id"]
                cmd["request_id"] = row["request_id"]
                commands.append(cmd)
                self.db.execute(
                    "UPDATE bridge_commands SET status='sent' WHERE id=?", (row["id"],)
                )
            ts = now()
            with contextlib.suppress(Exception):
                self.db.execute(
                    "UPDATE bridge_terminals SET last_seen=? WHERE platform=? AND account_ref=?",
                    (ts, platform, account_ref),
                )
            return {"ok": True, "commands": commands, "server_time": ts}
        except Exception as exc:  # noqa: BLE001
            log.exception("bridge poll failed")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def ack(self, platform: str, payload: dict[str, Any]) -> dict:
        """Store a command result: status acked|failed + result JSON, emit bus event."""
        try:
            request_id = str(payload.get("request_id", ""))
            if not request_id:
                return {"ok": False, "error": "request_id is required"}
            row = self.db.one(
                "SELECT id, status, account_ref FROM bridge_commands "
                "WHERE platform=? AND request_id=?",
                (platform, request_id),
            )
            if row is None:
                return {"ok": False, "error": f"unknown request_id {request_id}"}
            ok = bool(payload.get("ok"))
            result = {
                "ok": ok,
                "ticket": str(payload.get("ticket", "") or ""),
                "retcode": payload.get("retcode"),
                "detail": str(payload.get("detail", "") or ""),
                "price": payload.get("price"),
                "volume": payload.get("volume"),
                "position_ticket": str(payload.get("position_ticket", "") or ""),
            }
            self.db.execute(
                "UPDATE bridge_commands SET status=?, result=?, acked_at=? WHERE id=?",
                ("acked" if ok else "failed", Database.j(result), now(), row["id"]),
            )
            self.bus.emit(None, "bridge.event", {
                "platform": platform, "kind": "ack", "request_id": request_id,
                "ok": ok, "ticket": result["ticket"], "retcode": result["retcode"],
                "detail": result["detail"], "account_ref": row["account_ref"],
            })
            return {"ok": True, "status": "acked" if ok else "failed"}
        except Exception as exc:  # noqa: BLE001
            log.exception("bridge ack failed")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def get_command(self, request_id: str) -> dict[str, Any] | None:
        """Latest command row by request_id as dict (None if missing)."""
        row = self.db.one(
            "SELECT * FROM bridge_commands WHERE request_id=?", (str(request_id),)
        )
        return dict(row) if row else None

    # ------------------------------------------------------------ events
    def post_events(self, platform: str, payload: dict[str, Any]) -> dict:
        """Store BridgeEvents, refresh the terminal snapshot (meta JSON) and
        mirror account/positions into broker_accounts/positions when a
        chrono_mt5/chrono_mt4 account with login_ref=account_ref exists."""
        try:
            account_ref = str(payload.get("account_ref", "") or "")
            if not account_ref:
                return {"ok": False, "error": "account_ref is required"}
            events = payload.get("events") or []
            if not isinstance(events, list):
                return {"ok": False, "error": "events must be a list"}
            events = events[:MAX_EVENTS_PER_POST]

            stored_types: list[str] = []
            meta = self._terminal_meta(platform, account_ref)
            for evt in events:
                if isinstance(evt, str):
                    with contextlib.suppress(ValueError, TypeError):
                        evt = Database.pj(evt, {})  # type: ignore[assignment]
                if not isinstance(evt, dict):
                    continue
                ok, _errors = validate_event(evt)
                etype = evt.get("type", "")
                if not ok:
                    continue
                data = evt.get("data") or {}
                self.db.execute(
                    "INSERT INTO bridge_events(id, platform, account_ref, event, created_at) "
                    "VALUES(?,?,?,?,?)",
                    (new_id(), platform, account_ref, Database.j({"type": etype, "data": data}), now()),
                )
                stored_types.append(etype)
                self._merge_snapshot(meta, etype, data)

            user_id = self._mirror(platform, account_ref, meta)
            self._save_terminal_meta(platform, account_ref, meta)
            self.bus.emit(user_id, "bridge.event", {
                "platform": platform, "kind": "events", "account_ref": account_ref,
                "types": stored_types, "stored": len(stored_types),
            })
            return {"ok": True, "stored": len(stored_types), "types": stored_types}
        except Exception as exc:  # noqa: BLE001
            log.exception("bridge events failed")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _terminal_meta(self, platform: str, account_ref: str) -> dict[str, Any]:
        row = self.db.one(
            "SELECT meta FROM bridge_terminals WHERE platform=? AND account_ref=?",
            (platform, account_ref),
        )
        return Database.pj(row["meta"], {}) if row else {}

    def _save_terminal_meta(self, platform: str, account_ref: str, meta: dict[str, Any]) -> None:
        ts = now()
        cur = self.db.one(
            "SELECT id FROM bridge_terminals WHERE platform=? AND account_ref=?",
            (platform, account_ref),
        )
        if cur:
            self.db.execute(
                "UPDATE bridge_terminals SET meta=?, last_seen=? WHERE id=?",
                (Database.j(meta), ts, cur["id"]),
            )
        else:
            self.db.execute(
                "INSERT INTO bridge_terminals(id, platform, account_ref, meta, last_seen, "
                "created_at) VALUES(?,?,?,?,?,?)",
                (new_id(), platform, account_ref, Database.j(meta), ts, ts),
            )

    @staticmethod
    def _merge_snapshot(meta: dict[str, Any], etype: str, data: dict[str, Any]) -> None:
        """Fold an event into the terminal snapshot stored in bridge_terminals.meta."""
        if etype == "account":
            meta["account"] = data
        elif etype == "positions":
            positions = data.get("positions")
            if isinstance(positions, list):
                meta["positions"] = positions
                meta["positions_at"] = now()
        elif etype == "orders":
            orders = data.get("orders")
            if isinstance(orders, list):
                meta["orders"] = orders
        elif etype == "deals":
            deals = data.get("deals")
            if isinstance(deals, list):
                known = {str(d.get("ticket")) for d in meta.get("deals", []) if isinstance(d, dict)}
                merged = list(meta.get("deals", []))
                for d in deals:
                    if isinstance(d, dict) and str(d.get("ticket")) not in known:
                        merged.append(d)
                merged.sort(key=lambda d: str(d.get("ts", "")))
                meta["deals"] = merged[-MAX_META_DEALS:]
        elif etype == "order_update":
            upd = dict(data)
            positions = meta.get("positions") or []
            ticket = str(upd.get("ticket", ""))
            changed = False
            for i, p in enumerate(positions):
                if str(p.get("ticket")) == ticket:
                    for field in ("volume", "sl", "tp", "current_price", "profit", "status"):
                        if field in upd and upd[field] is not None:
                            positions[i][field] = upd[field]
                    changed = True
            if changed:
                meta["positions"] = positions
            meta.setdefault("order_updates", []).append(upd)
            meta["order_updates"] = meta["order_updates"][-MAX_META_DEALS:]

    # ------------------------------------------------------------ mirror
    def _mirror(self, platform: str, account_ref: str, meta: dict[str, Any]) -> str | None:
        """Best-effort mirror of account/positions into the core tables.
        Returns the mirrored account's user_id (for bus events) or None."""
        broker_platform = BROKER_PLATFORM.get(platform, f"chrono_{platform}")
        acc = self.db.one(
            "SELECT * FROM broker_accounts WHERE platform=? AND login_ref=?",
            (broker_platform, account_ref),
        )
        if acc is None:
            return None
        ts = now()
        acct = meta.get("account") or {}
        if isinstance(acct, dict) and acct:
            with contextlib.suppress(Exception):
                self.db.execute(
                    "UPDATE broker_accounts SET balance=?, equity=?, currency=?, "
                    "last_synced_at=? WHERE id=?",
                    (
                        float(acct.get("balance", acc["balance"]) or 0),
                        float(acct.get("equity", acc["equity"]) or 0),
                        str(acct.get("currency", acc["currency"]) or "USD"),
                        ts, acc["id"],
                    ),
                )
        positions = meta.get("positions")
        if isinstance(positions, list):
            self._mirror_positions(acc, positions, ts)
        return acc["user_id"]

    def _mirror_positions(self, acc: Any, positions: list[Any], ts: str) -> None:
        open_rows = self.db.query(
            "SELECT id, broker_ticket FROM positions WHERE account_id=? AND status='open'",
            (acc["id"],),
        )
        by_ticket = {r["broker_ticket"]: r for r in open_rows}
        seen: set[str] = set()
        for p in positions:
            if not isinstance(p, dict):
                continue
            try:
                ticket = str(p.get("ticket", "") or "")
                if not ticket:
                    continue
                seen.add(ticket)
                symbol = str(p.get("symbol", ""))
                side = str(p.get("side", "buy"))
                volume = float(p.get("volume", 0) or 0)
                open_price = float(p.get("open_price", 0) or 0)
                cur = float(p.get("current_price", 0) or open_price or 0)
                sl = p.get("sl")
                tp = p.get("tp")
                profit = float(p.get("profit", 0) or 0)
                if ticket in by_ticket:
                    self.db.execute(
                        "UPDATE positions SET volume=?, current_price=?, sl=?, tp=?, profit=? "
                        "WHERE id=?",
                        (volume, cur, sl, tp, profit, by_ticket[ticket]["id"]),
                    )
                else:
                    self.db.execute(
                        "INSERT INTO positions(id, user_id, account_id, broker_ticket, symbol, "
                        "side, volume, open_price, sl, tp, current_price, profit, status, "
                        "source, opened_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'open','bridge',?)",
                        (
                            new_id(), acc["user_id"], acc["id"], ticket, symbol, side,
                            volume, open_price, sl, tp, cur, profit,
                            str(p.get("opened_at", "") or ts),
                        ),
                    )
            except Exception:  # noqa: BLE001 — one bad position never blocks the rest
                log.debug("bridge mirror: skipped position %s", p.get("ticket"), exc_info=True)
        # positions that vanished from the snapshot are closed
        for ticket, row in by_ticket.items():
            if ticket not in seen:
                with contextlib.suppress(Exception):
                    self.db.execute(
                        "UPDATE positions SET status='closed', closed_at=?, close_price="
                        "COALESCE(close_price, current_price) WHERE id=?",
                        (ts, row["id"]),
                    )

    # ------------------------------------------------------------ snapshot
    def snapshot(self, platform: str, account_ref: str) -> dict[str, Any]:
        """Terminal snapshot (meta JSON): account, positions, orders, deals."""
        return self._terminal_meta(platform, str(account_ref))

    # ------------------------------------------------------------ health
    def health(self, platform: str) -> dict:
        try:
            cutoff = _iso_cutoff(HEALTH_WINDOW_SEC)
            rows = self.db.query(
                "SELECT COUNT(*) AS n FROM bridge_terminals WHERE platform=? AND last_seen>=?",
                (platform, cutoff),
            )
            return {"ok": True, "platform": platform, "terminals": rows[0]["n"] if rows else 0}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "platform": platform, "error": str(exc)}


# ---------------------------------------------------------------------- router
def create_bridge_server(platform: str, db: Database, bus: EventBus,
                         settings_obj: Any = None) -> APIRouter:
    """Build the /bridges/{platform}/v1 router (mounted by main.py)."""
    backend = ChronosBridgeBackend(db, bus, settings_obj)
    router = APIRouter(prefix=f"/bridges/{platform}/v1", tags=[f"bridge-{platform}"])

    def _auth(x_chronos_token: str | None) -> JSONResponse | None:
        ok, _dev = check_token(x_chronos_token)
        if not ok:
            return JSONResponse(status_code=401, content={"ok": False, "error": "unauthorized"})
        return None

    def _total(handler):  # type: ignore[no-untyped-def]
        """Wrap a handler so it can NEVER raise (always {"ok": false, ...})."""
        async def wrapped(payload: Any = Body(None),
                          x_chronos_token: str | None = Header(None,
                                                               alias="X-Chronos-Token")):
            try:
                denied = _auth(x_chronos_token)
                if denied is not None:
                    return denied
                if not isinstance(payload, dict):
                    return {"ok": False, "error": "body must be a JSON object"}
                return handler(payload)
            except Exception as exc:  # noqa: BLE001 — handlers never raise
                log.exception("bridge %s handler failed", platform)
                return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return wrapped

    router.post("/hello")(_total(lambda p: backend.hello(platform, p)))
    router.post("/poll")(
        _total(lambda p: backend.poll(platform, str(p.get("account_ref", "")))))
    router.post("/ack")(_total(lambda p: backend.ack(platform, p)))
    router.post("/events")(_total(lambda p: backend.post_events(platform, p)))

    @router.get("/health")
    async def bridge_health():
        return backend.health(platform)

    return router


# ----------------------------------------------------------- standalone runner
if __name__ == "__main__":  # pragma: no cover — manual ops tool
    import uvicorn
    from fastapi import FastAPI

    from ..config import settings
    from ..database import Database as DB
    from ..events import EventBus as Bus

    _app = FastAPI(title="Chronos Bridge (standalone)")
    _db = DB(settings.db_path)
    _bus = Bus(_db)
    _app.include_router(create_bridge_server("mt5", _db, _bus, settings))
    _app.include_router(create_bridge_server("mt4", _db, _bus, settings))
    uvicorn.run(_app, host="127.0.0.1", port=8000)
