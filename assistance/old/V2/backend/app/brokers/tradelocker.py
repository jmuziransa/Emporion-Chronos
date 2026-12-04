"""TradeLocker adapter (REST).

Improved from the original trading-bot `tl/` client: compact async client,
token refresh on 401, unified BrokerAdapter mapping.  Requires live
credentials (env + login + password + server); request shapes are covered by
MockTransport unit tests.
"""
from __future__ import annotations

import time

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


class TradeLockerAdapter(BrokerAdapter):
    platform = "tradelocker"

    def __init__(self, base_url: str | None = None, client: httpx.AsyncClient | None = None):
        self.base_url = (base_url or settings.tradelocker_base_url).rstrip("/")
        self._client = client
        self._tokens: dict[str, dict] = {}  # account_id -> {access, refresh, exp}

    async def _auth(self, ctx: AdapterContext, force: bool = False) -> str:
        cached = self._tokens.get(ctx.account_id)
        if cached and not force and cached["exp"] > time.time() + 30:
            return cached["access"]
        c = ctx.credentials
        if not all(c.get(k) for k in ("env", "login", "password", "server")):
            raise BrokerError("TradeLocker credentials require env/login/password/server",
                              platform="tradelocker")
        base = (c.get("base_url") or self.base_url).rstrip("/")
        body = {"env": c["env"], "login": int(c["login"]), "password": c["password"],
                "server": c["server"]}
        if self._client is not None:
            resp = await self._client.post(f"{base}/auth/jwt/issue", json=body)
        else:
            async with httpx.AsyncClient(timeout=15) as ac:
                resp = await ac.post(f"{base}/auth/jwt/issue", json=body)
        if resp.status_code != 200:
            raise BrokerError(f"TradeLocker auth failed: HTTP {resp.status_code}",
                              platform="tradelocker", detail=resp.text[:200])
        data = resp.json()
        self._tokens[ctx.account_id] = {
            "access": data["accessToken"],
            "refresh": data.get("refreshToken", ""),
            "exp": time.time() + float(data.get("expiresIn", 300)),
        }
        return data["accessToken"]

    async def _call(self, ctx: AdapterContext, method: str, path: str,
                    json_body: dict | None = None, _retry: bool = True) -> httpx.Response:
        token = await self._auth(ctx)
        base = (ctx.credentials.get("base_url") or self.base_url).rstrip("/")
        headers = {"Authorization": f"Bearer {token}"}
        if self._client is not None:
            resp = await self._client.request(method, f"{base}{path}", json=json_body,
                                              headers=headers, timeout=15)
        else:
            async with httpx.AsyncClient(timeout=15) as ac:
                resp = await ac.request(method, f"{base}{path}", json=json_body,
                                        headers=headers)
        if resp.status_code == 401 and _retry:      # token expired -> refresh once
            await self._auth(ctx, force=True)
            return await self._call(ctx, method, path, json_body, _retry=False)
        return resp

    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._call(ctx, "GET", "/trade/user/accounts")
        if resp.status_code != 200:
            raise BrokerError(f"TradeLocker connection failed: HTTP {resp.status_code}",
                              platform="tradelocker")
        return await self.get_account(ctx)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        acc_num = ctx.credentials.get("accNum") or ctx.credentials.get("account")
        resp = await self._call(ctx, "GET", f"/trade/accounts/{acc_num}/account")
        if resp.status_code != 200:
            raise BrokerError(f"TradeLocker account read failed: HTTP {resp.status_code}",
                              platform="tradelocker")
        d = resp.json()
        return AccountSnapshot(
            login=str(acc_num or ""), currency=d.get("currency", "USD"),
            balance=float(d.get("balance", 0.0) or 0),
            equity=float(d.get("equity", 0.0) or 0),
            server=d.get("serverName", ""), company="TradeLocker",
        )

    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        acc_num = ctx.credentials.get("accNum") or ctx.credentials.get("account")
        resp = await self._call(ctx, "GET", f"/trade/accounts/{acc_num}/positions")
        if resp.status_code != 200:
            raise BrokerError("TradeLocker positions read failed", platform="tradelocker")
        out = []
        for p in resp.json():
            side = "buy" if str(p.get("side", "")).lower() in ("buy", "long", "0") else "sell"
            out.append(BrokerPosition(
                ticket=str(p.get("id", p.get("positionId", ""))),
                symbol=p.get("symbol", ""), side=side,
                volume=float(p.get("qty", 0.0) or 0),
                open_price=float(p.get("avgPrice", 0.0) or 0),
                current_price=float(p.get("markPrice", p.get("lastPrice", 0.0)) or 0),
                sl=float(p["stopLoss"]) if p.get("stopLoss") else None,
                tp=float(p["takeProfit"]) if p.get("takeProfit") else None,
                profit=float(p.get("pl", 0.0) or 0),
            ))
        return out

    async def place_order(self, ctx: AdapterContext, *, symbol: str, side: str,
                          order_type: str = "market", volume: float,
                          price: float | None = None, sl: float | None = None,
                          tp: float | None = None, deviation: float = 20,
                          comment: str = "", client_order_id: str = "") -> PlaceOrderResult:
        acc_num = ctx.credentials.get("accNum") or ctx.credentials.get("account")
        body: dict = {"symbol": symbol,
                      "side": side.upper(),
                      "qty": volume,
                      "type": "MARKET" if order_type == "market" else "LIMIT",
                      "reduceOnly": False}
        if price is not None and order_type != "market":
            body["price"] = price
        if sl is not None:
            body["stopLoss"] = sl
        if tp is not None:
            body["takeProfit"] = tp
        if comment:
            body["comment"] = comment
        resp = await self._call(ctx, "POST", f"/trade/accounts/{acc_num}/orders", json_body=body)
        if resp.status_code not in (200, 201):
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}: {resp.text[:150]}")
        d = resp.json()
        return PlaceOrderResult(ok=True, order_ticket=str(d.get("orderId", d.get("id", ""))),
                                position_ticket=str(d.get("positionId", "")),
                                filled_price=float(d.get("avgPrice", 0.0) or 0),
                                filled_volume=volume, detail=d.get("status", ""))

    async def close_position(self, ctx: AdapterContext, ticket: str,
                             volume: float | None = None, deviation: float = 20) -> PlaceOrderResult:
        acc_num = ctx.credentials.get("accNum") or ctx.credentials.get("account")
        resp = await self._call(ctx, "DELETE", f"/trade/accounts/{acc_num}/positions/{ticket}")
        if resp.status_code not in (200, 204):
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}: {resp.text[:150]}")
        return PlaceOrderResult(ok=True, position_ticket=ticket)

    async def modify_position(self, ctx: AdapterContext, ticket: str,
                              sl: float | None = None, tp: float | None = None) -> PlaceOrderResult:
        acc_num = ctx.credentials.get("accNum") or ctx.credentials.get("account")
        body: dict = {}
        if sl is not None:
            body["stopLoss"] = sl
        if tp is not None:
            body["takeProfit"] = tp
        resp = await self._call(ctx, "PATCH", f"/trade/accounts/{acc_num}/positions/{ticket}",
                                json_body=body)
        if resp.status_code not in (200, 204):
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket, detail="modified")
