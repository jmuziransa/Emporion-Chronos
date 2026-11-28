"""Chronos Bridge client for MetaTrader 5 terminals.

``ChronosMT5Client`` implements the exact same :class:`BrokerAdapter`
interface as ``brokers/mt5.py`` (the mt5-httpapi adapter) but talks to a real
MetaTrader 5 terminal through OUR OWN Chronos Bridge — no third-party HTTP
API in the middle:

    enqueue bridge_commands (status=pending)
      -> terminal EA polls POST /bridges/mt5/v1/poll  (command -> sent)
      -> EA executes (OrderSend) and POSTs /ack       (acked | failed)
      -> client's wait loop sees the ack and maps it to PlaceOrderResult
      -> account/positions state is refreshed from the terminal snapshots
         the EA pushes to POST /events (cached in bridge_terminals.meta)

Platform id: ``chrono_mt5`` — display label: ``MetaTrader 5``.

Dedup: the last 512 ``client_order_id`` values are kept in a module-level
ring; a repeated ``place_order`` with the same id returns
``PlaceOrderResult(duplicate=True)`` WITHOUT enqueueing anything (retries
must use a fresh client_order_id — same semantics as a broker-side dedup).
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from ...brokers.base import (
    AccountSnapshot,
    AdapterContext,
    BrokerAdapter,
    BrokerDeal,
    BrokerError,
    BrokerOrder,
    BrokerPosition,
    PlaceOrderResult,
)
from ...database import Database
from ...events import EventBus
from ..common.protocol import expires_in, new_request_id
from ..server import ChronosBridgeBackend

# module-level dedup ring: last 512 client_order_ids -> request_id
_COID_RING: deque[tuple[str, str]] = deque(maxlen=512)
_COID_SEEN: dict[str, str] = {}


def _coid_remember(coid: str, request_id: str) -> None:
    """Record a client_order_id in the ring (evicting the oldest)."""
    if not coid:
        return
    if len(_COID_RING) == _COID_RING.maxlen:
        old_coid, _rid = _COID_RING.popleft()
        _COID_SEEN.pop(old_coid, None)
    _COID_RING.append((coid, request_id))
    _COID_SEEN[coid] = request_id


def _coid_lookup(coid: str) -> str | None:
    """Request id previously used for this client_order_id (None if fresh)."""
    return _COID_SEEN.get(coid)


class _ChronosClientBase(BrokerAdapter):
    """Shared Chronos Bridge adapter mechanics (used by MT5 + MT4 clients)."""

    platform = "chrono_base"
    display_name = "Chronos Bridge"
    bridge_platform = "mt5"          # wire platform of the bridge endpoints

    def __init__(self, db: Database, bus: EventBus, settings_obj: Any = None):
        self.db = db
        self.bus = bus
        self.settings = settings_obj
        self.backend = ChronosBridgeBackend(db, bus, settings_obj)

    # ------------------------------------------------------------ plumbing
    def _account_ref(self, ctx: AdapterContext) -> str:
        """Terminal account reference: MT login from credentials, else the
        bound account id (dev/demo fallback)."""
        creds = ctx.credentials or {}
        for key in ("account_ref", "account", "login", "login_ref", "mt5_login"):
            val = creds.get(key)
            if val:
                return str(val)
        return str(ctx.base_url or ctx.account_id)

    def _ack_timeout(self) -> float:
        return float(getattr(self.settings, "bridge_ack_timeout_sec", 10.0) or 10.0)

    def _snapshot(self, ctx: AdapterContext) -> dict[str, Any]:
        return self.backend.snapshot(self.bridge_platform, self._account_ref(ctx))

    async def _execute(self, ctx: AdapterContext, command: dict[str, Any],
                       ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """Enqueue a command for this terminal and wait for the ack.
        Returns ``(command_row, error)`` — exactly one is non-empty."""
        account_ref = self._account_ref(ctx)
        command.setdefault("request_id", new_request_id())
        command.setdefault("expires_at", expires_in(self._ack_timeout()))
        res = self.backend.enqueue(self.bridge_platform, account_ref, command)
        if not res.get("ok"):
            return None, res
        row = await self._wait_ack(res["request_id"])
        if row is None or row.get("status") not in ("acked", "failed"):
            return None, {"ok": False, "error": "bridge ack timeout"}
        return row, {}

    async def _wait_ack(self, request_id: str) -> dict[str, Any] | None:
        """Poll the command row until acked/failed/expired or timeout."""
        deadline = time.monotonic() + self._ack_timeout()
        row: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            row = self.backend.get_command(request_id)
            if row and row["status"] in ("acked", "failed", "expired"):
                return row
            await asyncio.sleep(0.05)
        return row

    @staticmethod
    def _result_of(row: dict[str, Any] | None,
                   fallback_detail: str = "no ack from terminal") -> PlaceOrderResult:
        """Map an acked command row to the unified PlaceOrderResult."""
        if row is None:
            return PlaceOrderResult(ok=False, detail=fallback_detail)
        result = Database.pj(row.get("result"), {}) or {}
        ok = row.get("status") == "acked" and bool(result.get("ok", False))
        ticket = str(result.get("position_ticket") or result.get("ticket") or "")
        try:
            price = float(result.get("price") or 0.0)
            volume = float(result.get("volume") or 0.0)
        except (TypeError, ValueError):
            price = volume = 0.0
        return PlaceOrderResult(
            ok=ok,
            order_ticket=str(result.get("ticket") or ""),
            position_ticket=ticket or str(result.get("ticket") or ""),
            filled_price=price,
            filled_volume=volume,
            detail=str(result.get("detail") or row.get("status", "")),
        )

    # ------------------------------------------------------------ dedup
    def _is_duplicate_coid(self, coid: str) -> str | None:
        """Return the original request_id when coid was seen, else None."""
        return _coid_lookup(coid)

    def _remember_coid(self, coid: str, request_id: str) -> None:
        """Record a client_order_id in the dedup ring."""
        _coid_remember(coid, request_id)

    def _duplicate_result(self, coid: str) -> PlaceOrderResult:
        """Result returned for a repeated client_order_id (no enqueue)."""
        request_id = self._is_duplicate_coid(coid) or ""
        detail = "duplicate client_order_id (dedup ring)"
        out = PlaceOrderResult(ok=True, duplicate=True, detail=detail)
        if request_id:
            row = self.backend.get_command(request_id)
            if row:
                prior = self._result_of(row)
                out.ok = prior.ok or True
                out.order_ticket = prior.order_ticket
                out.position_ticket = prior.position_ticket
                out.filled_price = prior.filled_price
                out.filled_volume = prior.filled_volume
                out.detail = f"{detail}; prior: {prior.detail}"
        return out

    # ------------------------------------------------------------ helpers
    def _positions_snapshot(self, ctx: AdapterContext) -> list[dict[str, Any]] | None:
        snap = self._snapshot(ctx)
        positions = snap.get("positions")
        return positions if isinstance(positions, list) else None

    def _position_volume(self, ctx: AdapterContext, ticket: str) -> float | None:
        for p in self._positions_snapshot(ctx) or []:
            if isinstance(p, dict) and str(p.get("ticket")) == str(ticket):
                try:
                    return float(p.get("volume", 0) or 0)
                except (TypeError, ValueError):
                    return None
        return None

    def _account_from_snapshot(self, ctx: AdapterContext) -> dict[str, Any] | None:
        acct = self._snapshot(ctx).get("account")
        return acct if isinstance(acct, dict) and acct else None

    async def _sync_snapshot(self, ctx: AdapterContext) -> dict[str, Any]:
        """Ask the terminal for a fresh snapshot (SYNC command) then re-read."""
        row, _err = await self._execute(ctx, {"action": "SYNC"})
        _ = row
        return self._snapshot(ctx)

    # ------------------------------------------------------------ interface
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        """Enqueue a PING and wait for the terminal to ack it."""
        row, err = await self._execute(ctx, {"action": "PING"})
        if row is None:
            raise BrokerError(
                f"Chronos Bridge terminal did not answer PING: {err.get('error', err)}",
                platform=self.platform,
            )
        result = Database.pj(row.get("result"), {}) or {}
        if not (row.get("status") == "acked" and result.get("ok")):
            raise BrokerError(
                f"Chronos Bridge PING failed: {result.get('detail', row.get('status'))}",
                platform=self.platform,
            )
        acct = self._account_from_snapshot(ctx)
        if acct:
            return self._account_snapshot(acct, ctx)
        return AccountSnapshot(login=self._account_ref(ctx))

    def _account_snapshot(self, acct: dict[str, Any], ctx: AdapterContext) -> AccountSnapshot:
        try:
            leverage = int(acct.get("leverage", 100) or 100)
        except (TypeError, ValueError):
            leverage = 100
        try:
            balance = float(acct.get("balance", 0.0) or 0.0)
            equity = float(acct.get("equity", balance) or balance)
        except (TypeError, ValueError):
            balance = equity = 0.0
        return AccountSnapshot(
            login=str(acct.get("login") or self._account_ref(ctx)),
            currency=str(acct.get("currency", "USD") or "USD"),
            balance=balance,
            equity=equity,
            leverage=leverage,
            server=str(acct.get("server", "") or ""),
            company=str(acct.get("company", "") or ""),
        )

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        acct = self._account_from_snapshot(ctx)
        if acct is None:
            snap = await self._sync_snapshot(ctx)
            acct = snap.get("account")
        if not isinstance(acct, dict) or not acct:
            raise BrokerError(
                "no account snapshot from terminal (has the EA posted /events?)",
                platform=self.platform,
            )
        return self._account_snapshot(acct, ctx)

    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        positions = self._positions_snapshot(ctx)
        if positions is None:
            positions = (await self._sync_snapshot(ctx)).get("positions") or []
        out: list[BrokerPosition] = []
        for p in positions:
            if not isinstance(p, dict):
                continue
            with contextlib.suppress(Exception):  # noqa: BLE001 — mirror never raises
                out.append(BrokerPosition(
                    ticket=str(p["ticket"]),
                    symbol=str(p.get("symbol", "")),
                    side=str(p.get("side", "buy")),
                    volume=float(p.get("volume", 0) or 0),
                    open_price=float(p.get("open_price", 0) or 0),
                    current_price=float(p.get("current_price", 0) or 0),
                    sl=_fopt(p.get("sl")),
                    tp=_fopt(p.get("tp")),
                    profit=float(p.get("profit", 0) or 0),
                    comment=str(p.get("comment", "") or ""),
                    opened_at=str(p.get("opened_at")) if p.get("opened_at") else None,
                ))
        return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        snap = self._snapshot(ctx)
        orders = snap.get("orders")
        if not isinstance(orders, list):
            orders = (await self._sync_snapshot(ctx)).get("orders") or []
        out: list[BrokerOrder] = []
        for o in orders:
            if not isinstance(o, dict):
                continue
            with contextlib.suppress(Exception):  # noqa: BLE001 — mirror never raises
                out.append(BrokerOrder(
                    ticket=str(o["ticket"]),
                    symbol=str(o.get("symbol", "")),
                    side=str(o.get("side", "buy")),
                    order_type=str(o.get("order_type", "limit")),
                    volume=float(o.get("volume", 0) or 0),
                    price=float(o.get("price", 0) or 0),
                    sl=_fopt(o.get("sl")),
                    tp=_fopt(o.get("tp")),
                    status=str(o.get("status", "placed")),
                ))
        return out

    async def place_order(self, ctx: AdapterContext, *, symbol: str, side: str,
                          order_type: str = "market", volume: float,
                          price: float | None = None, sl: float | None = None,
                          tp: float | None = None, deviation: float = 20,
                          comment: str = "", client_order_id: str = "") -> PlaceOrderResult:
        coid = client_order_id or f"ec-{new_request_id()}"
        if self._is_duplicate_coid(coid):
            return self._duplicate_result(coid)
        request_id = new_request_id()
        command: dict[str, Any] = {
            "action": "OPEN",
            "symbol": symbol,
            "side": side,
            "order_type": order_type,
            "volume": float(volume),
            "comment": comment,
            "client_order_id": coid,
            "request_id": request_id,
            "deviation": deviation,
        }
        if price is not None:
            command["price"] = float(price)
        if sl is not None:
            command["sl"] = float(sl)
        if tp is not None:
            command["tp"] = float(tp)
        row, err = await self._execute(ctx, command)
        self._remember_coid(coid, request_id)
        if row is None:
            return PlaceOrderResult(ok=False, detail=str(err.get("error", err)))
        return self._result_of(row)

    async def close_position(self, ctx: AdapterContext, ticket: str,
                             volume: float | None = None,
                             deviation: float = 20) -> PlaceOrderResult:
        """Close a position.  A ``volume`` below the mirrored position volume
        routes to CLOSE_PARTIAL (this is the copier partial-close path)."""
        ticket = str(ticket)
        if volume is not None and float(volume) > 0:
            full = self._position_volume(ctx, ticket)
            if full is not None and float(volume) + 1e-9 >= full:
                action, close_volume = "CLOSE", None
            else:
                action, close_volume = "CLOSE_PARTIAL", float(volume)
            command = {"action": action, "ticket": ticket, "deviation": deviation}
            if close_volume is not None:
                command["close_volume"] = close_volume
        else:
            command = {"action": "CLOSE", "ticket": ticket, "deviation": deviation}
        row, err = await self._execute(ctx, command)
        if row is None:
            return PlaceOrderResult(ok=False, detail=str(err.get("error", err)))
        return self._result_of(row)

    async def close_position_partial(self, ctx: AdapterContext, ticket: str,
                                     volume: float, deviation: float = 20,
                                     ) -> PlaceOrderResult:
        """Explicit partial close — CLOSE_PARTIAL command with close_volume."""
        if volume is None or float(volume) <= 0:
            return PlaceOrderResult(ok=False, detail="partial close volume must be > 0")
        command = {
            "action": "CLOSE_PARTIAL", "ticket": str(ticket),
            "close_volume": float(volume), "deviation": deviation,
        }
        row, err = await self._execute(ctx, command)
        if row is None:
            return PlaceOrderResult(ok=False, detail=str(err.get("error", err)))
        return self._result_of(row)

    async def modify_position(self, ctx: AdapterContext, ticket: str,
                              sl: float | None = None, tp: float | None = None,
                              ) -> PlaceOrderResult:
        if sl is None and tp is None:
            raise BrokerError("modify needs sl and/or tp (absolute prices)",
                              platform=self.platform)
        command: dict[str, Any] = {"action": "MODIFY", "ticket": str(ticket)}
        if sl is not None:
            command["sl"] = float(sl)
        if tp is not None:
            command["tp"] = float(tp)
        row, err = await self._execute(ctx, command)
        if row is None:
            return PlaceOrderResult(ok=False, detail=str(err.get("error", err)))
        return self._result_of(row)

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        """Cancel a pending order: a CLOSE command whose ticket refers to a
        pending order is executed as an order DELETE by the EA/simulator."""
        command = {"action": "CLOSE", "ticket": str(ticket), "comment": "cancel_pending"}
        row, err = await self._execute(ctx, command)
        if row is None:
            return PlaceOrderResult(ok=False, detail=str(err.get("error", err)))
        return self._result_of(row)

    async def get_history_deals(self, ctx: AdapterContext, ts_from: int, ts_to: int,
                                ) -> list[BrokerDeal]:
        deals = self._snapshot(ctx).get("deals")
        if not isinstance(deals, list):
            return []
        out: list[BrokerDeal] = []
        for d in deals:
            if not isinstance(d, dict):
                continue
            with contextlib.suppress(Exception):  # noqa: BLE001 — mirror never raises
                ts = _epoch_of(str(d.get("ts", "")))
                if ts is None or not (int(ts_from) <= ts <= int(ts_to)):
                    continue
                out.append(BrokerDeal(
                    ticket=str(d["ticket"]),
                    symbol=str(d.get("symbol", "")),
                    side=str(d.get("side", "buy")),
                    volume=float(d.get("volume", 0) or 0),
                    price=float(d.get("price", 0) or 0),
                    profit=float(d.get("profit", 0) or 0),
                    kind=str(d.get("kind", "exit")),
                    ts=str(d.get("ts", "")),
                ))
        return out


class ChronosMT5Client(_ChronosClientBase):
    """MetaTrader 5 terminal via the Chronos Bridge (platform id chrono_mt5).

    MT5 semantics: hedging accounts give every position its own ticket;
    volumes are lots; SL/TP are ABSOLUTE prices on the wire.
    """

    platform = "chrono_mt5"
    display_name = "MetaTrader 5"
    bridge_platform = "mt5"


# ------------------------------------------------------------------ helpers
def _fopt(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _epoch_of(iso: str) -> int | None:
    try:
        return int(datetime.fromisoformat(iso).timestamp())
    except (ValueError, TypeError):
        return None
