"""Alpaca adapter — REST via httpx against the paper endpoint (default).

Alpaca's trading API (Apache-2.0 SDK ``alpaca-py``; raw REST used here so no
extra dependency is needed):

  * paper base : ``https://paper-api.alpaca.markets`` (default)
  * live base  : ``https://api.alpaca.markets``
  * auth       : ``APCA-API-KEY-ID`` + ``APCA-API-SECRET-KEY`` headers
  * account    : ``GET /v2/account``
  * positions  : ``GET /v2/positions`` (qty < 0 = short)
  * orders     : ``POST /v2/orders`` (symbol, qty, side, type, time_in_force),
                 open orders ``GET /v2/orders?status=open``
  * close      : ``DELETE /v2/positions/{symbol}`` — partial close via the
                 ``qty`` (or ``percentage``) query parameter
  * history    : ``GET /v2/account/portfolio/history``

Credentials (``ctx.credentials``)::

    {"key_id": "...", "secret_key": "...", "base_url": "https://paper-api.alpaca.markets"}

Unconfigured credentials raise ``BrokerError`` before any HTTP traffic.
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

PAPER_BASE = "https://paper-api.alpaca.markets"
LIVE_BASE = "https://api.alpaca.markets"


class AlpacaAdapter(BrokerAdapter):
    """Alpaca trading REST adapter (paper default, httpx)."""

    platform = "alpaca"
    display_name = "Alpaca"

    def __init__(self, base_url: str | None = None, client: httpx.AsyncClient | None = None):
        configured = str(getattr(settings, "alpaca_base_url", "") or "").rstrip("/")
        self.base_url = (base_url or configured or PAPER_BASE).rstrip("/")
        self._client = client  # injectable for tests (httpx.MockTransport)

    def _headers(self, ctx: AdapterContext) -> dict[str, str]:
        creds = ctx.credentials or {}
        key_id = str(creds.get("key_id", creds.get("api_key_id", ""))).strip()
        secret = str(creds.get("secret_key", creds.get("api_secret_key", ""))).strip()
        if not key_id or not secret:
            raise BrokerError(
                "Alpaca credentials require 'key_id' and 'secret_key'",
                platform=self.platform,
            )
        return {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}

    def _base(self, ctx: AdapterContext) -> str:
        return (ctx.base_url or (ctx.credentials or {}).get("base_url")
                or self.base_url).rstrip("/")

    async def _call(self, ctx: AdapterContext, method: str, path: str,
                    json_body: dict | None = None,
                    params: dict | None = None) -> httpx.Response:
        url = f"{self._base(ctx)}{path}"
        headers = self._headers(ctx)
        try:
            if self._client is not None:
                return await self._client.request(
                    method, url, json=json_body, params=params,
                    headers=headers, timeout=15)
            async with httpx.AsyncClient(timeout=15) as ac:
                return await ac.request(method, url, json=json_body, params=params,
                                        headers=headers)
        except httpx.HTTPError as exc:
            raise BrokerError(f"Alpaca API unreachable: {exc}",
                              platform=self.platform) from exc

    @staticmethod
    def _json(resp: httpx.Response, what: str) -> dict | list:
        if resp.status_code >= 400:
            raise BrokerError(f"Alpaca {what}: HTTP {resp.status_code}",
                              platform="alpaca", detail=resp.text[:200])
        try:
            return resp.json()
        except ValueError as exc:
            raise BrokerError(f"Alpaca {what}: non-JSON body",
                              platform="alpaca", detail=resp.text[:200]) from exc

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        self._headers(ctx)          # raises when unconfigured
        return await self.get_account(ctx)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._call(ctx, "GET", "/v2/account")
        d = self._json(resp, "account")
        return AccountSnapshot(
            login=str(d.get("account_number", "")),
            currency=d.get("currency", "USD"),
            balance=float(d.get("cash", 0.0) or 0),
            equity=float(d.get("equity", 0.0) or 0),
            leverage=max(int(float(d.get("multiplier", 1) or 1)), 1),
            server="alpaca",
            company="Alpaca",
        )

    # ---------------------------------------------------------------- trading
    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        resp = await self._call(ctx, "GET", "/v2/positions")
        data = self._json(resp, "positions")
        out: list[BrokerPosition] = []
        for p in data if isinstance(data, list) else []:
            qty = float(p.get("qty", 0.0) or 0)
            out.append(BrokerPosition(
                ticket=str(p.get("asset_id", p.get("symbol", ""))),
                symbol=p.get("symbol", ""),
                side="buy" if qty >= 0 else "sell",
                volume=abs(qty),
                open_price=float(p.get("avg_entry_price", 0.0) or 0),
                current_price=float(p.get("current_price", 0.0) or 0),
                profit=float(p.get("unrealized_pl", 0.0) or 0),
            ))
        return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        resp = await self._call(ctx, "GET", "/v2/orders", params={"status": "open"})
        data = self._json(resp, "open orders")
        out: list[BrokerOrder] = []
        for o in data if isinstance(data, list) else []:
            otype = str(o.get("type", "limit")).lower()
            out.append(BrokerOrder(
                ticket=str(o.get("id", "")),
                symbol=o.get("symbol", ""),
                side=str(o.get("side", "buy")).lower(),
                order_type="stop" if "stop" in otype else "limit",
                volume=float(o.get("qty", 0.0) or 0),
                price=float(o.get("limit_price") or o.get("stop_price") or 0.0),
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
            "symbol": symbol.upper(),
            "qty": volume,
            "side": side.lower(),                    # buy | sell
            "type": "market" if order_type == "market" else "limit",
            "time_in_force": "day",
        }
        if price is not None and order_type != "market":
            body["limit_price"] = price
        if client_order_id:
            body["client_order_id"] = client_order_id[:48]
        resp = await self._call(ctx, "POST", "/v2/orders", json_body=body)
        if resp.status_code >= 400:
            return PlaceOrderResult(
                ok=False, detail=f"HTTP {resp.status_code}: {resp.text[:150]}")
        d = self._json(resp, "place order")
        return PlaceOrderResult(
            ok=True,
            order_ticket=str(d.get("id", "")),
            filled_price=float(d.get("filled_avg_price") or 0.0),
            filled_volume=float(d.get("filled_qty") or 0.0),
            detail=str(d.get("status", "")),
        )

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        # ticket is the symbol (or asset_id) — partial close via ?qty=
        params = {"qty": volume} if volume is not None else None
        resp = await self._call(ctx, "DELETE", f"/v2/positions/{ticket}", params=params)
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket,
                                filled_volume=volume or 0.0,
                                detail="partial close" if volume else "closed")

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None,
        tp: float | None = None,
    ) -> PlaceOrderResult:
        # Alpaca has no direct position modify — orders carry bracket legs.
        raise BrokerError(
            "Alpaca does not support position modify; use bracket orders "
            "(order_class=bracket with stop_loss/take_profit legs)",
            platform=self.platform,
        )

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        resp = await self._call(ctx, "DELETE", f"/v2/orders/{ticket}")
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, order_ticket=ticket, detail="canceled")

    # ---------------------------------------------------------------- history
    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        resp = await self._call(ctx, "GET", "/v2/account/portfolio/history",
                                params={"start": int(ts_from) * 1000,
                                        "end": int(ts_to) * 1000})
        d = self._json(resp, "portfolio history")
        timestamps = d.get("timestamp", []) if isinstance(d, dict) else []
        out: list[BrokerDeal] = []
        for ts in timestamps:
            out.append(BrokerDeal(
                ticket=f"eq-{ts}",
                symbol="_equity",
                side="buy",
                volume=0.0,
                price=0.0,
                ts=_iso(ts),
            ))
        return out


def _iso(ts) -> str:
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return ""
