"""Paper broker — deterministic in-process simulation.

Powers the demo environment and the test-suite: fills are instant, prices
follow a smooth deterministic walk (stable for a given timestamp), PnL uses
realistic contract sizes and quote-currency conversion.  Every paper account
lives in memory keyed by our broker_accounts.id and survives the process.
"""
from __future__ import annotations

import math
import threading
import time
from datetime import datetime, timezone
from typing import Optional

from .base import (
    AccountSnapshot,
    AdapterContext,
    BrokerAdapter,
    BrokerDeal,
    BrokerError,
    BrokerOrder,
    BrokerPosition,
    PlaceOrderResult,
)

# symbol -> (base price, contract size, quote)
SYMBOLS: dict[str, tuple[float, float, str]] = {
    "EURUSD": (1.0850, 100_000.0, "USD"),
    "GBPUSD": (1.2720, 100_000.0, "USD"),
    "USDJPY": (149.50, 100_000.0, "JPY"),
    "XAUUSD": (2380.00, 100.0, "USD"),
    "BTCUSD": (67_500.0, 1.0, "USD"),
    "US30": (39_500.0, 1.0, "USD"),
    "NAS100": (18_200.0, 1.0, "USD"),
}
SPREAD = 0.0002  # 2 pips-ish on FX; applied as fraction of price


def _phase(seed: str, salt: int) -> float:
    return (sum((i + 1) * ord(c) for i, c in enumerate(seed)) + salt) % 628 / 100.0


def paper_price(symbol: str, t: float | None = None) -> float:
    """Deterministic smooth price walk: same t -> same price."""
    if symbol not in SYMBOLS:
        raise BrokerError(f"Unknown paper symbol {symbol}", platform="paper")
    base, _, _ = SYMBOLS[symbol]
    t = t if t is not None else time.time()
    p1 = math.sin(t / 900.0 + _phase(symbol, 1))
    p2 = math.sin(t / 337.0 + _phase(symbol, 2)) * 0.6
    p3 = math.sin(t / 41.0 + _phase(symbol, 3)) * 0.05
    return base * (1.0 + 0.0015 * p1 + 0.0007 * p2 + 0.0002 * p3)


def contract_size(symbol: str) -> float:
    return SYMBOLS.get(symbol, (0.0, 100_000.0, "USD"))[1]


def _usd_profit(symbol: str, side: str, entry: float, exit_: float, volume: float) -> float:
    diff = (exit_ - entry) if side == "buy" else (entry - exit_)
    raw = diff * volume * contract_size(symbol)
    if SYMBOLS.get(symbol, (0, 0, "USD"))[2] == "JPY":
        raw = raw / max(paper_price("USDJPY"), 1.0)  # JPY quote -> USD
    return round(raw, 2)


class _PaperPosition:
    def __init__(self, ticket: int, symbol: str, side: str, volume: float, price: float,
                 sl: Optional[float], tp: Optional[float], comment: str, opened_at: str):
        self.ticket = ticket
        self.symbol = symbol
        self.side = side
        self.volume = volume
        self.open_price = price
        self.sl = sl
        self.tp = tp
        self.comment = comment
        self.opened_at = opened_at

    def profit(self) -> float:
        return _usd_profit(self.symbol, self.side, self.open_price,
                           paper_price(self.symbol), self.volume)


class _PaperAccount:
    def __init__(self, balance: float, currency: str = "USD", leverage: int = 100):
        self.balance = balance
        self.currency = currency
        self.leverage = leverage
        self.positions: dict[int, _PaperPosition] = {}
        self.pending: dict[int, dict] = {}
        self.deals: list[dict] = []
        self._ticket = 100_000
        self.created_at = time.time()

    def next_ticket(self) -> int:
        self._ticket += 1
        return self._ticket

    def equity(self) -> float:
        return round(self.balance + sum(p.profit() for p in self.positions.values()), 2)


class PaperBroker(BrokerAdapter):
    """Singleton simulated broker. Thread-safe via RLock."""
    platform = "paper"

    _instance: Optional["PaperBroker"] = None
    _lock = threading.RLock()

    def __new__(cls) -> "PaperBroker":
        with cls._lock:
            if cls._instance is None:
                inst = super().__new__(cls)
                inst._accounts: dict[str, _PaperAccount] = {}
                inst._ids: set[str] = set()
                cls._instance = inst
            return cls._instance

    # ---- account management (called by the accounts service) ----
    def create_account(self, account_id: str, starting_balance: float = 10_000.0) -> None:
        with self._lock:
            if account_id not in self._accounts:
                self._accounts[account_id] = _PaperAccount(starting_balance)
                self._ids.add(account_id)

    def delete_account(self, account_id: str) -> None:
        with self._lock:
            self._accounts.pop(account_id, None)
            self._ids.discard(account_id)

    def _acc(self, ctx: AdapterContext) -> _PaperAccount:
        acc = self._accounts.get(ctx.account_id)
        if acc is None:
            raise BrokerError("Paper account not found (was it deleted?)", platform="paper")
        return acc

    # ---- BrokerAdapter ----
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        return self._snapshot(ctx, self._acc(ctx))

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        return self._snapshot(ctx, self._acc(ctx))

    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        acc = self._acc(ctx)
        with self._lock:
            out = []
            for p in list(acc.positions.values()):
                out.append(BrokerPosition(
                    ticket=str(p.ticket), symbol=p.symbol, side=p.side, volume=p.volume,
                    open_price=p.open_price, current_price=paper_price(p.symbol),
                    sl=p.sl, tp=p.tp, profit=p.profit(), comment=p.comment,
                    opened_at=p.opened_at,
                ))
            return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        acc = self._acc(ctx)
        with self._lock:
            return [
                BrokerOrder(ticket=str(t), symbol=o["symbol"], side=o["side"],
                            order_type=o["order_type"], volume=o["volume"], price=o["price"],
                            sl=o.get("sl"), tp=o.get("tp"))
                for t, o in acc.pending.items()
            ]

    async def place_order(self, ctx: AdapterContext, *, symbol: str, side: str,
                          order_type: str = "market", volume: float,
                          price: float | None = None, sl: float | None = None,
                          tp: float | None = None, deviation: float = 20,
                          comment: str = "", client_order_id: str = "") -> PlaceOrderResult:
        if symbol not in SYMBOLS:
            raise BrokerError(f"Unknown symbol {symbol}", platform="paper")
        if volume <= 0:
            raise BrokerError("Volume must be positive", platform="paper")
        acc = self._acc(ctx)
        side = side.lower()
        if side not in ("buy", "sell"):
            raise BrokerError(f"Invalid side {side}", platform="paper")

        # idempotency: same client_order_id -> duplicate, never fill twice
        if client_order_id:
            with self._lock:
                for d in acc.deals:
                    if d.get("client_order_id") == client_order_id:
                        return PlaceOrderResult(
                            ok=True, duplicate=True, detail="duplicate client_order_id",
                            order_ticket=str(d["order_ticket"]),
                            position_ticket=str(d["position_ticket"]) or "",
                            filled_price=d["price"], filled_volume=d["volume"],
                        )

        with self._lock:
            if order_type == "market":
                mid = paper_price(symbol)
                fill = mid * (1 + SPREAD / 2) if side == "buy" else mid * (1 - SPREAD / 2)
                ticket = acc.next_ticket()
                pos = _PaperPosition(ticket, symbol, side, volume, round(fill, 5), sl, tp,
                                     comment, datetime.now(timezone.utc).isoformat(timespec="seconds"))
                acc.positions[ticket] = pos
                acc.deals.append({
                    "ticket": acc.next_ticket(), "symbol": symbol, "side": side,
                    "volume": volume, "price": round(fill, 5), "profit": 0.0,
                    "kind": "entry", "ts": pos.opened_at,
                    "position_ticket": ticket, "order_ticket": ticket,
                    "client_order_id": client_order_id,
                })
                return PlaceOrderResult(ok=True, order_ticket=str(ticket),
                                        position_ticket=str(ticket),
                                        filled_price=round(fill, 5), filled_volume=volume)
            # pending order (limit / stop) — paper: track, no engine fills pending yet
            ticket = acc.next_ticket()
            acc.pending[ticket] = {"symbol": symbol, "side": side, "order_type": order_type,
                                   "volume": volume, "price": price or 0.0, "sl": sl, "tp": tp,
                                   "client_order_id": client_order_id}
            return PlaceOrderResult(ok=True, order_ticket=str(ticket), detail="pending placed")

    async def close_position(self, ctx: AdapterContext, ticket: str,
                             volume: float | None = None, deviation: float = 20) -> PlaceOrderResult:
        acc = self._acc(ctx)
        with self._lock:
            pos = acc.positions.get(int(ticket))
            if pos is None:
                raise BrokerError(f"Position {ticket} not found", platform="paper")
            vol = pos.volume if volume is None or volume >= pos.volume else volume
            mid = paper_price(pos.symbol)
            close_price = mid * (1 - SPREAD / 2) if pos.side == "buy" else mid * (1 + SPREAD / 2)
            close_price = round(close_price, 5)
            profit = _usd_profit(pos.symbol, pos.side, pos.open_price, close_price, vol)
            acc.balance = round(acc.balance + profit, 2)
            deal_ticket = acc.next_ticket()
            acc.deals.append({
                "ticket": deal_ticket, "symbol": pos.symbol,
                "side": "sell" if pos.side == "buy" else "buy",
                "volume": vol, "price": close_price, "profit": profit,
                "kind": "exit", "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "position_ticket": pos.ticket, "order_ticket": deal_ticket,
                "client_order_id": "",
            })
            if vol >= pos.volume:
                acc.positions.pop(pos.ticket, None)
            else:
                pos.volume = round(pos.volume - vol, 2)
            return PlaceOrderResult(ok=True, order_ticket=str(deal_ticket),
                                    position_ticket=str(pos.ticket),
                                    filled_price=close_price, filled_volume=vol, detail=str(profit))

    async def modify_position(self, ctx: AdapterContext, ticket: str,
                              sl: float | None = None, tp: float | None = None) -> PlaceOrderResult:
        acc = self._acc(ctx)
        with self._lock:
            pos = acc.positions.get(int(ticket))
            if pos is None:
                raise BrokerError(f"Position {ticket} not found", platform="paper")
            if sl is not None:
                pos.sl = sl
            if tp is not None:
                pos.tp = tp
            return PlaceOrderResult(ok=True, position_ticket=str(pos.ticket), detail="modified")

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        acc = self._acc(ctx)
        with self._lock:
            if acc.pending.pop(int(ticket), None) is None:
                raise BrokerError(f"Order {ticket} not found", platform="paper")
            return PlaceOrderResult(ok=True, detail="canceled")

    async def get_history_deals(self, ctx: AdapterContext, ts_from: int, ts_to: int) -> list[BrokerDeal]:
        acc = self._acc(ctx)
        with self._lock:
            out = []
            for d in acc.deals:
                ts = datetime.fromisoformat(d["ts"]).timestamp() if d["ts"] else 0
                if ts_from <= ts <= ts_to:
                    out.append(BrokerDeal(
                        ticket=str(d["ticket"]), symbol=d["symbol"], side=d["side"],
                        volume=d["volume"], price=d["price"], profit=d["profit"],
                        kind=d["kind"], ts=d["ts"],
                    ))
            return out

    # ---- internals ----
    def _snapshot(self, ctx: AdapterContext, acc: _PaperAccount) -> AccountSnapshot:
        return AccountSnapshot(login=ctx.account_id, currency=acc.currency,
                               balance=round(acc.balance, 2), equity=acc.equity(),
                               leverage=acc.leverage, server="EmporionPaper",
                               company="Emporion Chronos (paper)")
