"""Broker adapter contract + unified types.

Every platform (paper, MT5 via mt5-httpapi, TradeLocker, Match-Trader)
implements the same async interface so the engine and trading services stay
platform-agnostic — same pattern as the original trading-bot broker/ package.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class AccountSnapshot:
    login: str
    currency: str = "USD"
    balance: float = 0.0
    equity: float = 0.0
    leverage: int = 100
    server: str = ""
    company: str = ""


@dataclass
class BrokerPosition:
    ticket: str
    symbol: str
    side: str            # buy | sell
    volume: float
    open_price: float
    current_price: float
    sl: Optional[float] = None
    tp: Optional[float] = None
    profit: float = 0.0
    comment: str = ""
    magic: str = ""        # broker EA/magic identifier ("" when unavailable)
    opened_at: Optional[str] = None


@dataclass
class BrokerOrder:      # pending order on the broker
    ticket: str
    symbol: str
    side: str
    order_type: str     # limit | stop
    volume: float
    price: float
    sl: Optional[float] = None
    tp: Optional[float] = None
    status: str = "placed"


@dataclass
class PlaceOrderResult:
    ok: bool
    order_ticket: str = ""
    position_ticket: str = ""
    filled_price: float = 0.0
    filled_volume: float = 0.0
    duplicate: bool = False
    detail: str = ""


@dataclass
class BrokerDeal:
    ticket: str
    symbol: str
    side: str
    volume: float
    price: float
    profit: float = 0.0
    kind: str = "exit"   # entry | exit
    ts: str = ""


@dataclass
class AdapterContext:
    """Everything an adapter needs to reach its platform."""
    account_id: str                     # our broker_accounts.id
    credentials: dict[str, Any] = field(default_factory=dict)
    base_url: str = ""


class BrokerError(Exception):
    def __init__(self, message: str, *, platform: str = "", detail: Any = None):
        super().__init__(message)
        self.platform = platform
        self.detail = detail


class BrokerAdapter:
    """Async base class for platform adapters."""
    platform = "base"

    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        raise NotImplementedError

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        raise NotImplementedError

    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        raise NotImplementedError

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        raise NotImplementedError

    async def place_order(
        self,
        ctx: AdapterContext,
        *,
        symbol: str,
        side: str,
        order_type: str = "market",
        volume: float,
        price: float | None = None,
        sl: float | None = None,
        tp: float | None = None,
        deviation: float = 20,
        comment: str = "",
        client_order_id: str = "",
    ) -> PlaceOrderResult:
        raise NotImplementedError

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        raise NotImplementedError

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None, tp: float | None = None,
    ) -> PlaceOrderResult:
        raise NotImplementedError

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        raise NotImplementedError

    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        raise NotImplementedError
