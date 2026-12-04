"""Tradier adapter — REST (sandbox default) with Bearer token auth.

Tradier Brokerage REST surface:

  * sandbox base : ``https://sandbox.tradier.com`` (default — paper-safe)
  * live base    : ``https://api.tradier.com``
  * auth         : ``Authorization: Bearer <access_token>``
  * accounts     : ``GET /v1/accounts`` → [{account_number, ...}]
  * balances     : ``GET /v1/accounts/{id}/balances``
  * positions    : ``GET /v1/accounts/{id}/positions``
  * orders       : ``GET /v1/accounts/{id}/orders`` (working),
                   ``POST /v1/accounts/{id}/orders`` (class, symbol, side,
                   quantity, type, price, duration), cancel
                   ``DELETE /v1/accounts/{id}/orders/{order_id}``
  * close        : Tradier closes via an opposite-side order (or the position
                   close helper on newer schemas) — partial close = reduced
                   quantity.

Credentials (``ctx.credentials``)::

    {"token": "< Tradier access token >", "account_id": "<account number>",
     "base_url": "https://sandbox.tradier.com"}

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

SANDBOX_BASE = "https://sandbox.tradier.com"
LIVE_BASE = "https://api.tradier.com"


class TradierAdapter(BrokerAdapter):
    """Tradier REST adapter (sandbox default, Bearer token)."""

    platform = "tradier"
    display_name = "Tradier"

    def __init__(self, base_url: str | None = None, client: httpx.AsyncClient | None = None):
        configured = str(getattr(settings, "tradier_base_url", "") or "").rstrip("/")
        self.base_url = (base_url or configured or SANDBOX_BASE).rstrip("/")
        self._client = client  # injectable for tests (httpx.MockTransport)

    def _auth(self, ctx: AdapterContext) -> dict[str, str]:
        token = str((ctx.credentials or {}).get("token", "")).strip()
        if not token:
            raise BrokerError("Tradier credentials require 'token'",
                              platform=self.platform)
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def _account_id(self, ctx: AdapterContext) -> str:
        acc = str((ctx.credentials or {}).get("account_id", "")).strip()
        if not acc:
            raise BrokerError("Tradier credentials require 'account_id'",
                              platform=self.platform)
        return acc

    def _base(self, ctx: AdapterContext) -> str:
        return (ctx.base_url or (ctx.credentials or {}).get("base_url")
                or self.base_url).rstrip("/")

    def _path(self, ctx: AdapterContext, suffix: str) -> str:
        return f"{self._base(ctx)}/v1/accounts/{self._account_id(ctx)}{suffix}"

    async def _call(self, ctx: AdapterContext, method: str, path: str,
                    json_body: dict | None = None,
                    params: dict | None = None) -> httpx.Response:
        try:
            if self._client is not None:
                return await self._client.request(
                    method, path, json=json_body, params=params,
                    headers=self._auth(ctx), timeout=15)
            async with httpx.AsyncClient(timeout=15) as ac:
                return await ac.request(method, path, json=json_body, params=params,
                                        headers=self._auth(ctx))
        except httpx.HTTPError as exc:
            raise BrokerError(f"Tradier API unreachable: {exc}",
                              platform=self.platform) from exc

    @staticmethod
    def _unwrap(resp: httpx.Response, what: str) -> dict | list:
        """Tradier wraps payloads: {"<what>": {"<things>": [...]}} — unwrap."""
        if resp.status_code >= 400:
            raise BrokerError(f"Tradier {what}: HTTP {resp.status_code}",
                              platform="tradier", detail=resp.text[:200])
        try:
            data = resp.json()
        except ValueError as exc:
            raise BrokerError(f"Tradier {what}: non-JSON body",
                              platform="tradier", detail=resp.text[:200]) from exc
        if isinstance(data, dict):
            for value in data.values():
                if isinstance(value, (dict, list)):
                    return value
        return data

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        # ping = cheap authorized read (accounts list on the base URL)
        headers = self._auth(ctx)
        url = f"{self._base(ctx)}/v1/accounts"
        try:
            if self._client is not None:
                resp = await self._client.get(url, headers=headers, timeout=15)
            else:
                async with httpx.AsyncClient(timeout=15) as ac:
                    resp = await ac.get(url, headers=headers)
        except httpx.HTTPError as exc:
            raise BrokerError(f"Tradier ping failed: {exc}",
                              platform=self.platform) from exc
        if resp.status_code >= 400:
            raise BrokerError(f"Tradier ping: HTTP {resp.status_code}",
                              platform=self.platform)
        return await self.get_account(ctx)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._call(ctx, "GET", self._path(ctx, "/balances"))
        d = self._unwrap(resp, "balances")
        if isinstance(d, dict):
            d = d.get("balances", d)
        return AccountSnapshot(
            login=self._account_id(ctx),
            currency=str((d or {}).get("currency", "USD") or "USD"),
            balance=float((d or {}).get("total_cash", 0.0) or 0),
            equity=float((d or {}).get("total_equity", 0.0) or 0),
            server="tradier",
            company="Tradier",
        )

    # ---------------------------------------------------------------- trading
    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        resp = await self._call(ctx, "GET", self._path(ctx, "/positions"))
        d = self._unwrap(resp, "positions")
        items = d.get("position", []) if isinstance(d, dict) else (d or [])
        if isinstance(items, dict):        # single position comes unwrapped
            items = [items]
        out: list[BrokerPosition] = []
        for p in items:
            qty = float(p.get("quantity", 0.0) or 0)
            out.append(BrokerPosition(
                ticket=str(p.get("id", "")),
                symbol=p.get("symbol", ""),
                side="buy" if qty >= 0 else "sell",
                volume=abs(qty),
                open_price=float(p.get("cost_basis", 0.0) or 0),
                current_price=float(p.get("close_price", 0.0) or 0),
                profit=float(p.get("gain_loss", 0.0) or 0),
            ))
        return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        resp = await self._call(ctx, "GET", self._path(ctx, "/orders"))
        d = self._unwrap(resp, "orders")
        items = d.get("order", []) if isinstance(d, dict) else (d or [])
        if isinstance(items, dict):
            items = [items]
        out: list[BrokerOrder] = []
        for o in items:
            otype = str(o.get("type", "limit")).lower()
            out.append(BrokerOrder(
                ticket=str(o.get("id", "")),
                symbol=o.get("symbol", ""),
                side=str(o.get("side", "buy")).lower(),
                order_type="stop" if "stop" in otype else "limit",
                volume=float(o.get("quantity", 0.0) or 0),
                price=float(o.get("price", 0.0) or 0),
                status=str(o.get("status", "placed")),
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
            "class": "equity",
            "symbol": symbol.upper(),
            "side": side.lower(),
            "quantity": str(volume),
            "type": "market" if order_type == "market" else "limit",
            "duration": "day",
        }
        if price is not None and order_type != "market":
            body["price"] = str(price)
        resp = await self._call(ctx, "POST", self._path(ctx, "/orders"), json_body=body)
        if resp.status_code >= 400:
            return PlaceOrderResult(
                ok=False, detail=f"HTTP {resp.status_code}: {resp.text[:150]}")
        d = self._unwrap(resp, "place order")
        if isinstance(d, dict):
            order = d.get("order", d)
        else:
            order = {}
        return PlaceOrderResult(
            ok=True,
            order_ticket=str(order.get("id", "")),
            detail=str(order.get("status", "")),
        )

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        # Tradier: closing = opposite-side order for `volume` (or full quantity)
        resp = await self._call(ctx, "GET", self._path(ctx, "/positions"))
        d = self._unwrap(resp, "positions")
        items = d.get("position", []) if isinstance(d, dict) else (d or [])
        if isinstance(items, dict):
            items = [items]
        match = next((p for p in items
                      if str(p.get("symbol")) == ticket or str(p.get("id")) == ticket), None)
        if match is None:
            return PlaceOrderResult(ok=False, detail=f"position {ticket} not found")
        qty = float(match.get("quantity", 0.0) or 0)
        close_qty = abs(qty) if volume is None else min(volume, abs(qty))
        side = "sell" if qty >= 0 else "buy"
        body: dict = {
            "class": "equity",
            "symbol": str(match.get("symbol", ticket)).upper(),
            "side": side,
            "quantity": str(close_qty),
            "type": "market",
            "duration": "day",
        }
        resp = await self._call(ctx, "POST", self._path(ctx, "/orders"), json_body=body)
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, position_ticket=ticket,
                                filled_volume=close_qty,
                                detail="partial close" if volume else "closed")

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None,
        tp: float | None = None,
    ) -> PlaceOrderResult:
        raise BrokerError(
            "Tradier does not support position modify; use exit/contingent orders",
            platform=self.platform,
        )

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        resp = await self._call(
            ctx, "DELETE", self._path(ctx, f"/orders/{ticket}"))
        if resp.status_code >= 400:
            return PlaceOrderResult(ok=False, detail=f"HTTP {resp.status_code}")
        return PlaceOrderResult(ok=True, order_ticket=ticket, detail="canceled")

    # ---------------------------------------------------------------- history
    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        raise BrokerError(
            "Tradier history requires the transactions endpoint (fill history) "
            "— not enabled for this account yet", platform=self.platform,
        )


def _iso(ts) -> str:  # pragma: no cover — helper kept for future fill history
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return ""
