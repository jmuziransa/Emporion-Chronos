"""DXtrade REST adapter (Devexperts) — basic-auth REST client.

DXtrade exposes a per-broker REST surface (``https://<broker>.dx.trade``) with
HTTP basic auth (username + password) and JSON payloads.  Endpoint shapes used
here follow the public DXtrade web-trading REST conventions:

  * ``GET  /api/v1/ping``              — liveness probe (cheap auth check)
  * ``GET  /api/v1/accounts``          — account list / balances
  * ``GET  /api/v1/positions``         — open positions
  * ``GET  /api/v1/orders``            — working (pending) orders
  * ``POST /api/v1/orders``            — place order
  * ``DELETE /api/v1/positions/{id}``  — close position (optional ``volume``
    query/body field for partial closes)
  * ``PATCH /api/v1/positions/{id}``   — modify SL/TP
  * ``DELETE /api/v1/orders/{id}``     — cancel pending order
  * ``GET  /api/v1/deals``             — closed trade history

Credentials (``ctx.credentials``)::

    {"username": "...", "password": "...", "base_url": "https://broker.dx.trade"}

Unconfigured credentials raise ``BrokerError`` before any HTTP traffic.  The
adapter is paper-safe by default: without explicit credentials nothing is ever
sent anywhere.
"""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from ..config import settings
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

_ORDER_TYPES = {
    ("buy", "market"): "Market",
    ("sell", "market"): "Market",
    ("buy", "limit"): "Limit",
    ("sell", "limit"): "Limit",
    ("buy", "stop"): "Stop",
    ("sell", "stop"): "Stop",
}


# config.py is owned by another task — read optional overrides defensively
_DEFAULT_BASE = "https://broker.dx.trade"


class DXTradeAdapter(BrokerAdapter):
    """DXtrade REST adapter (httpx + basic auth)."""

    platform = "dxtrade"
    display_name = "DXtrade"

    def __init__(self, base_url: str | None = None, client: httpx.AsyncClient | None = None):
        configured = str(getattr(settings, "dxtrade_base_url", "") or "").rstrip("/")
        self.base_url = (base_url or configured or _DEFAULT_BASE).rstrip("/")
        self._client = client  # injectable for tests (httpx.MockTransport)

    def _auth(self, ctx: AdapterContext) -> tuple[str, str]:
        creds = ctx.credentials or {}
        username = str(creds.get("username", "")).strip()
        password = str(creds.get("password", "")).strip()
        if not username or not password:
            raise BrokerError(
                "DXtrade credentials require 'username' and 'password'",
                platform=self.platform,
            )
        return username, password

    def _base(self, ctx: AdapterContext) -> str:
        return (ctx.base_url or (ctx.credentials or {}).get("base_url")
                or self.base_url).rstrip("/")

    async def _call(self, ctx: AdapterContext, method: str, path: str,
                    json_body: dict | None = None,
                    params: dict | None = None) -> httpx.Response:
        username, password = self._auth(ctx)
        url = f"{self._base(ctx)}{path}"
        try:
            if self._client is not None:
                return await self._client.request(
                    method, url, json=json_body, params=params,
                    auth=(username, password), timeout=15)
            async with httpx.AsyncClient(timeout=15) as ac:
                return await ac.request(method, url, json=json_body, params=params,
                                        auth=(username, password))
        except httpx.HTTPError as exc:
            raise BrokerError(f"DXtrade API unreachable: {exc}",
                              platform=self.platform) from exc

    @staticmethod
    def _data(resp: httpx.Response, what: str) -> dict | list:
        if resp.status_code >= 400:
            raise BrokerError(f"DXtrade {what}: HTTP {resp.status_code}",
                              platform="dxtrade", detail=resp.text[:200])
        try:
            return resp.json()
        except ValueError as exc:
            raise BrokerError(f"DXtrade {what}: non-JSON body",
                              platform="dxtrade", detail=resp.text[:200]) from exc

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        """Ping the REST surface with basic auth, then read the account."""
        resp = await self._call(ctx, "GET", "/api/v1/ping")
        self._data(resp, "ping")
        return await self.get_account(ctx)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._call(ctx, "GET", "/api/v1/accounts")
        data = self._data(resp, "accounts")
        if isinstance(data, list):
            data = data[0] if data else {}
        return AccountSnapshot(
            login=str(data.get("id", data.get("login", "")) or ""),
            currency=data.get("currency", "USD"),
            balance=float(data.get("balance", data.get("cash", 0.0)) or 0),
            equity=float(data.get("equity", 0.0) or 0),
            leverage=int(float(data.get("leverage", 100) or 100)),
            server=data.get("server", "DXtrade"),
            company="DXtrade",
        )

    # ---------------------------------------------------------------- trading
    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        resp = await self._call(ctx, "GET", "/api/v1/positions")
        data = self._data(resp, "positions")
        out: list[BrokerPosition] = []
        for p in data if isinstance(data, list) else []:
            out.append(BrokerPosition(
                ticket=str(p.get("id", "")),
                symbol=p.get("symbol", ""),
                side=str(p.get("side", "buy")).lower(),
                volume=float(p.get("quantity", p.get("volume", 0.0)) or 0),
                open_price=float(p.get("avgPrice", p.get("openPrice", 0.0)) or 0),
                current_price=float(p.get("marketPrice", p.get("currentPrice", 0.0)) or 0),
                sl=float(p["stopLoss"]) if p.get("stopLoss") else None,
                tp=float(p["takeProfit"]) if p.get("takeProfit") else None,
                profit=float(p.get("pnl", 0.0) or 0),
                comment=p.get("comment", "") or "",
            ))
        return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        resp = await self._call(ctx, "GET", "/api/v1/orders")
        data = self._data(resp, "orders")
        out: list[BrokerOrder] = []
        for o in data if isinstance(data, list) else []:
            otype = str(o.get("type", "Limit")).lower()
            out.append(BrokerOrder(
                ticket=str(o.get("id", "")),
                symbol=o.get("symbol", ""),
                side=str(o.get("side", "buy")).lower(),
                order_type="stop" if "stop" in otype else "limit",
                volume=float(o.get("quantity", o.get("volume", 0.0)) or 0),
                price=float(o.get("price", 0.0) or 0),
                sl=float(o["stopLoss"]) if o.get("stopLoss") else None,
                tp=float(o["takeProfit"]) if o.get("takeProfit") else None,
                status="placed",
            ))
        return out

    async def place_order(
        self, ctx: AdapterContext, *, symbol: str, side: str,
        order_type: str = "market", volume: float,
        price: float | None = None, sl: float | None = None,
        tp: float | None = None, deviation: float = 20,
        comment: str = "", client_order_id: str = "",
    ) -> PlaceOrderResult:
        body: dict = {
            "symbol": symbol,
            "side": side.capitalize(),          # Buy | Sell
            "type": _ORDER_TYPES.get((side.lower(), order_type.lower()), "Market"),
            "quantity": volume,
        }
        if price is not None and order_type != "market":
            body["price"] = price
        if sl is not None:
            body["stopLoss"] = sl
        if tp is not None:
            body["takeProfit"] = tp
        if comment:
            body["comment"] = comment
        if client_order_id:
            body["clientOrderId"] = client_order_id
        resp = await self._call(ctx, "POST", "/api/v1/orders", json_body=body)
        if resp.status_code >= 400:
            return PlaceOrderResult(
                ok=False, detail=f"HTTP {resp.status_code}: {resp.text[:150]}")
        d = self._data(resp, "place order")
        if isinstance(d, list):
            d = d[0] if d else {}
        return PlaceOrderResult(
            ok=True,
            order_ticket=str(d.get("id", d.get("orderId", ""))),
            position_ticket=str(d.get("positionId", "")),
            filled_price=float(d.get("avgPrice", d.get("price", 0.0)) or 0),
            filled_volume=float(d.get("filledQuantity", 0.0) or 0),
            detail=str(d.get("status", "")),
        )

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        params = {"volume": volume} if volume is not None else None
        resp = await self._call(ctx, "DELETE", f"/api/v1/positions/{ticket}",
                                params=params)
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket,
                                filled_volume=volume or 0.0,
                                detail="partial close" if volume else "closed")

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None,
        tp: float | None = None,
    ) -> PlaceOrderResult:
        body: dict = {}
        if sl is not None:
            body["stopLoss"] = sl
        if tp is not None:
            body["takeProfit"] = tp
        if not body:
            raise BrokerError("modify needs sl and/or tp", platform=self.platform)
        resp = await self._call(ctx, "PATCH", f"/api/v1/positions/{ticket}",
                                json_body=body)
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket, detail="modified")

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        resp = await self._call(ctx, "DELETE", f"/api/v1/orders/{ticket}")
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, order_ticket=ticket, detail="canceled")

    # ---------------------------------------------------------------- history
    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        resp = await self._call(ctx, "GET", "/api/v1/deals",
                                params={"from": int(ts_from), "to": int(ts_to)})
        data = self._data(resp, "deals")
        out: list[BrokerDeal] = []
        for d in data if isinstance(data, list) else []:
            out.append(BrokerDeal(
                ticket=str(d.get("id", "")),
                symbol=d.get("symbol", ""),
                side=str(d.get("side", "buy")).lower(),
                volume=float(d.get("quantity", d.get("volume", 0.0)) or 0),
                price=float(d.get("price", 0.0) or 0),
                profit=float(d.get("pnl", 0.0) or 0),
                kind=str(d.get("kind", "exit")).lower(),
                ts=_iso(d.get("ts") or d.get("timestamp")),
            ))
        return out


def _iso(ts) -> str:
    if not ts:
        return ""
    try:
        seconds = float(ts)
        if seconds > 1e12:      # milliseconds
            seconds /= 1000.0
        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return ""
