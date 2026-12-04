"""Match-Trader adapter (Broker API v2, static Bearer token).

Improved from the original trading-bot `mt/rest.py` client.  Requires a live
API token from the Match-Trader back-office; request shapes covered by
MockTransport unit tests.
"""
from __future__ import annotations

import httpx

from ..config import settings
from .base import (
    AccountSnapshot,
    AdapterContext,
    BrokerAdapter,
    BrokerError,
    BrokerPosition,
    PlaceOrderResult,
)


class MatchTraderAdapter(BrokerAdapter):
    platform = "matchtrader"

    def __init__(self, base_url: str | None = None, client: httpx.AsyncClient | None = None):
        self.base_url = (base_url or settings.matchtrader_base_url).rstrip("/")
        self._client = client

    async def _call(self, ctx: AdapterContext, method: str, path: str,
                    json_body: dict | None = None) -> httpx.Response:
        token = ctx.credentials.get("token", "")
        if not token:
            raise BrokerError("Match-Trader credentials require 'token'", platform="matchtrader")
        base = (ctx.credentials.get("base_url") or self.base_url).rstrip("/")
        headers = {"Authorization": f"Bearer {token}",
                   "Accept": "application/json"}
        if self._client is not None:
            return await self._client.request(method, f"{base}{path}", json=json_body,
                                              headers=headers, timeout=15)
        async with httpx.AsyncClient(timeout=15) as ac:
            return await ac.request(method, f"{base}{path}", json=json_body,
                                    headers=headers)

    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._call(ctx, "GET", "/accounts")
        if resp.status_code != 200:
            raise BrokerError(f"Match-Trader connection failed: HTTP {resp.status_code}",
                              platform="matchtrader")
        return await self.get_account(ctx)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._call(ctx, "GET", "/accounts")
        if resp.status_code != 200:
            raise BrokerError("Match-Trader account read failed", platform="matchtrader")
        data = resp.json()
        d = data[0] if isinstance(data, list) and data else data
        return AccountSnapshot(
            login=str(d.get("login", "") or ""),
            currency=d.get("currency", "USD"),
            balance=float(d.get("balance", 0.0) or 0),
            equity=float(d.get("equity", 0.0) or 0),
            server=d.get("serverName", ""), company="Match-Trader",
        )

    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        resp = await self._call(ctx, "GET", "/positions")
        if resp.status_code != 200:
            raise BrokerError("Match-Trader positions read failed", platform="matchtrader")
        out = []
        for p in resp.json():
            side = str(p.get("side", "buy")).lower()
            out.append(BrokerPosition(
                ticket=str(p.get("id", "")),
                symbol=p.get("symbol", ""), side="buy" if side in ("buy", "long") else "sell",
                volume=float(p.get("volume", 0.0) or 0),
                open_price=float(p.get("openPrice", 0.0) or 0),
                current_price=float(p.get("currentPrice", 0.0) or 0),
                sl=float(p["sl"]) if p.get("sl") else None,
                tp=float(p["tp"]) if p.get("tp") else None,
                profit=float(p.get("profit", 0.0) or 0),
            ))
        return out

    async def place_order(self, ctx: AdapterContext, *, symbol: str, side: str,
                          order_type: str = "market", volume: float,
                          price: float | None = None, sl: float | None = None,
                          tp: float | None = None, deviation: float = 20,
                          comment: str = "", client_order_id: str = "") -> PlaceOrderResult:
        body: dict = {"symbol": symbol,
                      "side": side.upper(),
                      "volume": volume,
                      "type": "MARKET" if order_type == "market" else "LIMIT"}
        if price is not None and order_type != "market":
            body["price"] = price
        if sl is not None:
            body["sl"] = sl
        if tp is not None:
            body["tp"] = tp
        if comment:
            body["comment"] = comment
        resp = await self._call(ctx, "POST", "/orders", json_body=body)
        if resp.status_code not in (200, 201):
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}: {resp.text[:150]}")
        d = resp.json()
        return PlaceOrderResult(ok=True, order_ticket=str(d.get("orderId", d.get("id", ""))),
                                position_ticket=str(d.get("positionId", "")),
                                detail=d.get("status", ""))

    async def close_position(self, ctx: AdapterContext, ticket: str,
                             volume: float | None = None, deviation: float = 20) -> PlaceOrderResult:
        resp = await self._call(ctx, "POST", f"/positions/{ticket}/close",
                                json_body={"volume": volume} if volume else {})
        if resp.status_code not in (200, 204):
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket)

    async def modify_position(self, ctx: AdapterContext, ticket: str,
                              sl: float | None = None, tp: float | None = None) -> PlaceOrderResult:
        body: dict = {}
        if sl is not None:
            body["sl"] = sl
        if tp is not None:
            body["tp"] = tp
        resp = await self._call(ctx, "PATCH", f"/positions/{ticket}", json_body=body)
        if resp.status_code not in (200, 204):
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket, detail="modified")
