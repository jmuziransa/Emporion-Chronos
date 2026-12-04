"""Chronos Bridge terminal simulator (MT5) — a fake MetaTrader for tests.

``TerminalSimulator`` acts exactly like the EmporionChronos EA would: it
HELLOs, polls pending commands through the very same
:class:`~app.bridges.server.ChronosBridgeBackend` the HTTP router uses,
executes each command with deterministic fills, acks it, and pushes
account/positions/orders/deals/order_update events back to the server.

Determinism: market fills happen at the last price plus/minus a fixed
slippage of 2 bps (buy pays up, sell gets down) — no RNG, so tests can
assert exact volumes and approximate prices.  The last price moves to each
fill so sequential trades fill at different prices.

This is what makes the end-to-end bridge tests possible without MetaTrader:
place -> poll+execute+ack -> partial close -> close -> positions synced.
"""
from __future__ import annotations

import asyncio
from typing import Any

from ...database import now
from ..server import ChronosBridgeBackend

# MT5 retcodes (subset)
RETCODE_DONE = 10009
RETCODE_PLACED = 10008
RETCODE_INVALID = 10013
RETCODE_POSITION_CLOSED = 10036

# deterministic seed prices + contract sizes (forex 100k, gold 100)
_SEED_PRICES: dict[str, float] = {
    "EURUSD": 1.10000, "GBPUSD": 1.25000, "XAUUSD": 2300.00, "USDJPY": 150.000,
}
_CONTRACT_SIZES: dict[str, float] = {"EURUSD": 100_000.0, "GBPUSD": 100_000.0,
                                     "USDJPY": 100_000.0, "XAUUSD": 100.0}
_DEFAULT_CONTRACT = 100_000.0


class TerminalSimulator:
    """Fake MetaTrader 5 terminal (netting=off -> one ticket per position)."""

    def __init__(self, platform: str, db, bus, account_ref: str, token: str = "",
                 settings_obj: Any = None, starting_balance: float = 10_000.0,
                 currency: str = "USD"):
        self.platform = platform
        self.db = db
        self.bus = bus
        self.account_ref = str(account_ref)
        self.token = token
        self.backend = ChronosBridgeBackend(db, bus, settings_obj)
        self.balance = float(starting_balance)
        self.currency = currency
        self.prices: dict[str, float] = dict(_SEED_PRICES)
        self.positions: dict[str, dict[str, Any]] = {}
        self.pending_orders: dict[str, dict[str, Any]] = {}
        self.deals: list[dict[str, Any]] = []
        self._deals_posted = 0
        self._pending_updates: list[dict[str, Any]] = []
        self._next_ticket = 500_001
        self.slippage_bps = 2.0
        # MT4 nuance: netting — one position per symbol (merge on same side,
        # reduce/flip on opposite side).  MT5: hedging — a ticket per open.
        self.netting = platform == "mt4"

    # ------------------------------------------------------------ helpers
    @property
    def equity(self) -> float:
        return self.balance + sum(float(p.get("profit", 0.0)) for p in self.positions.values())

    def _contract(self, symbol: str) -> float:
        return _CONTRACT_SIZES.get(symbol, _DEFAULT_CONTRACT)

    def _last(self, symbol: str) -> float:
        return self.prices.get(symbol, 100.0)

    def _fill_price(self, symbol: str, side: str) -> float:
        """Deterministic fill: last price +/- slippage_bps (buy pays up)."""
        base = self._last(symbol)
        slip = base * self.slippage_bps / 10_000.0
        px = base + slip if side == "buy" else base - slip
        return round(px, 5)

    def _profit(self, pos: dict[str, Any], price: float) -> float:
        direction = 1.0 if pos["side"] == "buy" else -1.0
        return round((price - pos["open_price"]) * direction * pos["volume"]
                     * self._contract(pos["symbol"]), 2)

    def _ticket(self) -> str:
        t = self._next_ticket
        self._next_ticket += 1
        return str(t)

    def _entry(self, cmd: dict[str, Any], ticket: str, price: float, volume: float) -> None:
        symbol = str(cmd.get("symbol", ""))
        self.positions[ticket] = {
            "ticket": ticket, "symbol": symbol, "side": str(cmd.get("side", "buy")),
            "volume": round(volume, 5), "open_price": price,
            "sl": cmd.get("sl"), "tp": cmd.get("tp"),
            "current_price": price, "profit": 0.0,
            "comment": str(cmd.get("comment", "") or ""),
            "client_order_id": str(cmd.get("client_order_id", "") or ""),
            "opened_at": now(),
        }
        self.deals.append({
            "ticket": f"d{ticket}", "position_ticket": ticket, "symbol": symbol,
            "side": str(cmd.get("side", "buy")), "volume": round(volume, 5),
            "price": price, "profit": 0.0, "kind": "entry", "ts": now(),
        })

    def _exit(self, ticket: str, volume: float, price: float, reason: str) -> float:
        """Close `volume` of a position at `price`; returns realized profit."""
        pos = self.positions[ticket]
        volume = min(volume, pos["volume"])
        share = volume / pos["volume"] if pos["volume"] else 0.0
        realized = round(self._profit(pos, price) * share, 2)
        self.balance = round(self.balance + realized, 2)
        self.deals.append({
            "ticket": f"d{self._next_ticket}", "position_ticket": ticket,
            "symbol": pos["symbol"], "side": "sell" if pos["side"] == "buy" else "buy",
            "volume": round(volume, 5), "price": price, "profit": realized,
            "kind": "exit", "ts": now(), "reason": reason,
        })
        self._next_ticket += 1
        remaining = round(pos["volume"] - volume, 5)
        if remaining <= 1e-9:
            del self.positions[ticket]
        else:
            pos["volume"] = remaining
        # the last price moves to the fill (deterministic drift)
        self.prices[pos["symbol"]] = price
        return realized

    def _queue_update(self, ticket: str, remaining: float, kind: str,
                      price: float, volume: float) -> None:
        self._pending_updates.append({
            "ticket": ticket, "kind": kind, "price": price, "volume": volume,
            "remaining_volume": remaining, "status": "open" if remaining > 0 else "closed",
            "ts": now(),
        })

    @staticmethod
    def _ack(request_id: str, ok: bool, *, ticket: str = "", retcode: int = 0,
             detail: str = "", price: float = 0.0, volume: float = 0.0,
             position_ticket: str = "") -> dict[str, Any]:
        return {
            "request_id": str(request_id), "ok": ok, "ticket": str(ticket),
            "retcode": retcode, "detail": detail, "price": price,
            "volume": volume, "position_ticket": str(position_ticket or ticket),
        }

    # ------------------------------------------------------------ protocol
    async def hello(self) -> dict[str, Any]:
        """Announce the terminal (POST /hello equivalent)."""
        await asyncio.sleep(0)
        return self.backend.hello(self.platform, {
            "platform": self.platform,
            "account_login": self.account_ref,
            "broker": "Chronos Simulator",
            "currency": self.currency,
            "leverage": 100,
            "symbols": sorted(self.prices.keys()),
            "timezone_utc_offset": 0,
            "terminal_build": 4200,
        })

    async def poll_once(self) -> list[dict[str, Any]]:
        """Fetch pending commands, execute each one, ack each one."""
        await asyncio.sleep(0)
        res = self.backend.poll(self.platform, self.account_ref)
        acks: list[dict[str, Any]] = []
        for cmd in res.get("commands", []):
            ack = self.execute(cmd)
            self.backend.ack(self.platform, ack)
            acks.append(ack)
        return acks

    async def pump(self) -> list[dict[str, Any]]:
        """One terminal heartbeat: poll+execute+ack, then push events."""
        await asyncio.sleep(0)
        acks = await self.poll_once()
        await self.post_events()
        return acks

    async def post_events(self) -> dict[str, Any]:
        """Push account/positions/orders/deals snapshots + queued updates."""
        await asyncio.sleep(0)
        events: list[dict[str, Any]] = [
            {"type": "account", "data": {
                "login": self.account_ref, "currency": self.currency,
                "balance": round(self.balance, 2), "equity": round(self.equity, 2),
                "leverage": 100, "server": "ChronosSim", "company": "Chronos Simulator",
            }},
            {"type": "positions", "data": {"positions": [
                dict(p, profit=round(self._profit(p, p["current_price"]), 2))
                for p in self.positions.values()
            ]}},
            {"type": "orders", "data": {"orders": [
                dict(o) for o in self.pending_orders.values()
            ]}},
        ]
        for upd in self._pending_updates:
            events.append({"type": "order_update", "data": upd})
        self._pending_updates = []
        if len(self.deals) > self._deals_posted:
            events.append({"type": "deals", "data": {
                "deals": self.deals[self._deals_posted:]}})
            self._deals_posted = len(self.deals)
        return self.backend.post_events(self.platform, {
            "account_ref": self.account_ref, "events": events,
        })

    # ------------------------------------------------------------ execution
    def execute(self, cmd: dict[str, Any]) -> dict[str, Any]:
        """Execute one BridgeCommand deterministically; returns the ack payload."""
        request_id = str(cmd.get("request_id", ""))
        action = str(cmd.get("action", ""))
        try:
            if action == "PING":
                return self._ack(request_id, True, retcode=RETCODE_DONE, detail="pong")
            if action == "SYNC":
                return self._ack(request_id, True, retcode=RETCODE_DONE, detail="sync ok")
            if action == "OPEN":
                return self._open(cmd)
            if action == "MODIFY":
                return self._modify(cmd)
            if action == "CLOSE":
                return self._close(cmd)
            if action == "CLOSE_PARTIAL":
                return self._close_partial(cmd)
            if action == "CLOSE_ALL":
                return self._close_all(cmd)
            return self._ack(request_id, False, retcode=RETCODE_INVALID,
                             detail=f"unsupported action '{action}'")
        except Exception as exc:  # noqa: BLE001 — simulator never crashes the test
            return self._ack(request_id, False, retcode=10011,
                             detail=f"{type(exc).__name__}: {exc}")

    def _open(self, cmd: dict[str, Any]) -> dict[str, Any]:
        request_id = str(cmd.get("request_id", ""))
        symbol = str(cmd.get("symbol", ""))
        side = str(cmd.get("side", "buy"))
        order_type = str(cmd.get("order_type", "market"))
        volume = float(cmd.get("volume") or 0)
        if volume <= 0:
            return self._ack(request_id, False, retcode=RETCODE_INVALID, detail="bad volume")

        if order_type == "market":
            price = self._fill_price(symbol, side)
            if self.netting:
                return self._open_netted(cmd, request_id, price, volume)
            ticket = self._ticket()
            self._entry(cmd, ticket, price, volume)
            self.prices[symbol] = price
            return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                             detail="filled", price=price, volume=volume)

        # pending order (limit / stop): stays 'placed' until price crosses
        price = float(cmd.get("price") or 0)
        if price <= 0:
            return self._ack(request_id, False, retcode=RETCODE_INVALID,
                             detail="limit/stop requires price")
        ticket = self._ticket()
        self.pending_orders[ticket] = {
            "ticket": ticket, "symbol": symbol, "side": side,
            "order_type": order_type, "volume": round(volume, 5), "price": price,
            "sl": cmd.get("sl"), "tp": cmd.get("tp"), "status": "placed",
            "comment": str(cmd.get("comment", "") or ""), "created_at": now(),
        }
        return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_PLACED,
                         detail="pending placed", price=price, volume=volume)

    def _open_netted(self, cmd: dict[str, Any], request_id: str, price: float,
                     volume: float) -> dict[str, Any]:
        """MT4 netting: one position per symbol — merge same side, net opposite."""
        symbol = str(cmd.get("symbol", ""))
        side = str(cmd.get("side", "buy"))
        existing = next((p for p in self.positions.values() if p["symbol"] == symbol), None)
        if existing is None:
            ticket = self._ticket()
            self._entry(cmd, ticket, price, volume)
            self.prices[symbol] = price
            return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                             detail="filled", price=price, volume=volume)
        if existing["side"] == side:
            total = existing["volume"] + volume
            avg = round((existing["open_price"] * existing["volume"] + price * volume)
                        / total, 5)
            existing["volume"] = round(total, 5)
            existing["open_price"] = avg
            self.deals.append({
                "ticket": f"d{self._next_ticket}", "position_ticket": existing["ticket"],
                "symbol": symbol, "side": side, "volume": round(volume, 5),
                "price": price, "profit": 0.0, "kind": "entry", "ts": now(),
            })
            self._next_ticket += 1
            self.prices[symbol] = price
            return self._ack(request_id, True, ticket=existing["ticket"],
                             retcode=RETCODE_DONE, detail="netting merge",
                             price=price, volume=round(total, 5))
        # opposite side: net out the existing position, flip the remainder
        opposite_volume = volume
        close_volume = min(existing["volume"], opposite_volume)
        realized = self._exit(existing["ticket"], close_volume, price, "netting flip")
        remaining = round(opposite_volume - close_volume, 5)
        if remaining > 1e-9:
            ticket = self._ticket()
            self._entry(cmd, ticket, price, remaining)
            return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                             detail=f"netting flip (realized {realized})",
                             price=price, volume=remaining)
        return self._ack(request_id, True, ticket=existing["ticket"],
                         retcode=RETCODE_DONE, detail=f"netted (realized {realized})",
                         price=price, volume=close_volume)

    def _modify(self, cmd: dict[str, Any]) -> dict[str, Any]:
        request_id = str(cmd.get("request_id", ""))
        ticket = str(cmd.get("ticket", ""))
        if ticket in self.positions:
            pos = self.positions[ticket]
            if cmd.get("sl") is not None:
                pos["sl"] = cmd.get("sl")
            if cmd.get("tp") is not None:
                pos["tp"] = cmd.get("tp")
            self._queue_update(ticket, pos["volume"], "modify", pos["current_price"], 0.0)
            return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                             detail="sl/tp modified")
        if ticket in self.pending_orders:
            order = self.pending_orders[ticket]
            if cmd.get("sl") is not None:
                order["sl"] = cmd.get("sl")
            if cmd.get("tp") is not None:
                order["tp"] = cmd.get("tp")
            return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                             detail="pending sl/tp modified")
        return self._ack(request_id, False, retcode=RETCODE_POSITION_CLOSED,
                         detail=f"ticket {ticket} not found")

    def _close(self, cmd: dict[str, Any]) -> dict[str, Any]:
        """Full close of a position; CLOSE on a pending-order ticket cancels it."""
        request_id = str(cmd.get("request_id", ""))
        ticket = str(cmd.get("ticket", ""))
        if ticket in self.pending_orders:
            del self.pending_orders[ticket]
            return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                             detail="pending order canceled")
        if ticket not in self.positions:
            return self._ack(request_id, False, retcode=RETCODE_POSITION_CLOSED,
                             detail=f"ticket {ticket} not found")
        pos = self.positions[ticket]
        price = self._fill_price(pos["symbol"], "sell" if pos["side"] == "buy" else "buy")
        realized = self._exit(ticket, pos["volume"], price, "close")
        self._queue_update(ticket, 0.0, "close", price, pos["volume"])
        return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                         detail=f"closed (realized {realized})", price=price,
                         volume=pos["volume"])

    def _close_partial(self, cmd: dict[str, Any]) -> dict[str, Any]:
        """Partial close: reduce volume, remember remaining for order_update."""
        request_id = str(cmd.get("request_id", ""))
        ticket = str(cmd.get("ticket", ""))
        close_volume = float(cmd.get("close_volume") or 0)
        if ticket not in self.positions:
            return self._ack(request_id, False, retcode=RETCODE_POSITION_CLOSED,
                             detail=f"ticket {ticket} not found")
        if close_volume <= 0:
            return self._ack(request_id, False, retcode=RETCODE_INVALID,
                             detail="close_volume must be > 0")
        pos = self.positions[ticket]
        close_volume = min(close_volume, pos["volume"])
        price = self._fill_price(pos["symbol"], "sell" if pos["side"] == "buy" else "buy")
        realized = self._exit(ticket, close_volume, price, "partial close")
        # _exit already reduced (or removed) the position — read what is left
        remaining = round(self.positions[ticket]["volume"], 5) \
            if ticket in self.positions else 0.0
        self._queue_update(ticket, remaining, "partial_close", price, close_volume)
        return self._ack(request_id, True, ticket=ticket, retcode=RETCODE_DONE,
                         detail=f"partial close (realized {realized}, remaining {remaining})",
                         price=price, volume=close_volume)

    def _close_all(self, cmd: dict[str, Any]) -> dict[str, Any]:
        request_id = str(cmd.get("request_id", ""))
        closed = 0
        for ticket in list(self.positions.keys()):
            pos = self.positions[ticket]
            price = self._fill_price(pos["symbol"],
                                     "sell" if pos["side"] == "buy" else "buy")
            self._exit(ticket, pos["volume"], price, "close_all")
            self._queue_update(ticket, 0.0, "close_all", price, pos["volume"])
            closed += 1
        return self._ack(request_id, True, retcode=RETCODE_DONE,
                         detail=f"closed {closed} positions")
