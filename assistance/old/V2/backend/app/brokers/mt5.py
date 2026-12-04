"""MT5 adapter for mt5-httpapi (https://codeberg.org/psyb0t/mt5-httpapi).

mt5-httpapi runs MetaTrader 5 inside a Windows VM behind nginx:
    http://<host>:8888/<broker>/<account>/...
with Bearer-token auth and real-UTC timestamps.  This adapter maps our
unified BrokerAdapter interface onto that REST surface.

Hardening applied on top of the raw API (bug-fixes):
  * safe retries: 503 with Retry-After / 504 mt5 call timeout -> one retry
  * retcode handling: 201 = 10009 DONE, other retcodes surface the broker
    comment instead of silently "succeeding"
  * non-JSON error bodies (Flask/nginx HTML) are wrapped, never crash parsing
  * client_order_id sanitised to the API's 1..31 chars [A-Za-z0-9._:-] rule
  * duplicate:true responses map to our PlaceOrderResult(duplicate=True)
  * 10010 DONE_PARTIAL on close -> returns ok with partial info (caller
    re-reads position state instead of double-closing)
"""
from __future__ import annotations

import asyncio
import re
import time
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
    ("buy", "market"): "BUY",
    ("sell", "market"): "SELL",
    ("buy", "limit"): "BUY_LIMIT",
    ("sell", "limit"): "SELL_LIMIT",
    ("buy", "stop"): "BUY_STOP",
    ("sell", "stop"): "SELL_STOP",
}
_COID_RE = re.compile(r"[^A-Za-z0-9._:-]")


def sanitize_client_order_id(coid: str) -> str:
    """mt5-httpapi: id is 1..31 chars of [letters digits . _ : -]."""
    cleaned = _COID_RE.sub("-", coid)[:31]
    return cleaned or f"ec-{int(time.time())}"


class MT5HTTPAdapter(BrokerAdapter):
    platform = "mt5"

    def __init__(self, base_url: str | None = None, client: httpx.AsyncClient | None = None):
        self.base_url = (base_url or settings.mt5_base_url).rstrip("/")
        self._client = client  # injectable for tests (httpx.MockTransport)

    def _url(self, ctx: AdapterContext, path: str) -> str:
        creds = ctx.credentials
        broker = str(creds.get("broker", "")).strip("/")
        account = str(creds.get("account", "")).strip("/")
        if not broker or not account:
            raise BrokerError("MT5 credentials require 'broker' and 'account'", platform="mt5")
        base = (ctx.base_url or creds.get("base_url") or self.base_url).rstrip("/")
        return f"{base}/{broker}/{account}/{path.lstrip('/')}"

    def _headers(self, ctx: AdapterContext) -> dict[str, str]:
        token = ctx.credentials.get("token", "")
        return {"Authorization": f"Bearer {token}"} if token else {}

    async def _request(self, ctx: AdapterContext, method: str, path: str,
                       json_body: dict | None = None, params: dict | None = None,
                       _retries: int = 1) -> httpx.Response:
        url = self._url(ctx, path)
        try:
            if self._client is not None:
                resp = await self._client.request(method, url, json=json_body, params=params,
                                                  headers=self._headers(ctx), timeout=15)
            else:
                async with httpx.AsyncClient(timeout=15) as ac:
                    resp = await ac.request(method, url, json=json_body, params=params,
                                            headers=self._headers(ctx))
        except httpx.HTTPError as exc:
            raise BrokerError(f"MT5 API unreachable: {exc}", platform="mt5") from exc

        # transient MT5-side conditions -> single retry
        if resp.status_code in (503, 504) and _retries > 0:
            await asyncio.sleep(0.2)
            return await self._request(ctx, method, path, json_body, params, _retries - 1)
        return resp

    @staticmethod
    def _json_or_error(resp: httpx.Response, what: str) -> dict:
        try:
            data = resp.json()
        except ValueError:
            snippet = resp.text[:200]
            raise BrokerError(
                f"MT5 API {what}: HTTP {resp.status_code} (non-JSON body)",
                platform="mt5", detail=snippet,
            )
        if resp.status_code >= 400:
            raise BrokerError(
                f"MT5 API {what}: HTTP {resp.status_code}",
                platform="mt5", detail=data,
            )
        return data

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._request(ctx, "GET", "/ping")
        data = self._json_or_error(resp, "ping")
        if data.get("status") != "ok":
            raise BrokerError(f"MT5 terminal not healthy: {data}", platform="mt5")
        return await self.get_account(ctx)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        resp = await self._request(ctx, "GET", "/account")
        data = self._json_or_error(resp, "account")
        if "error" in data and "login" not in data:
            raise BrokerError(f"MT5 account error: {data['error']}", platform="mt5")
        return AccountSnapshot(
            login=str(data.get("login", "")),
            currency=data.get("currency", "USD"),
            balance=float(data.get("balance", 0.0)),
            equity=float(data.get("equity", 0.0)),
            leverage=int(data.get("leverage", 100) or 100),
            server=data.get("server", ""),
            company=data.get("company", ""),
        )

    # ---------------------------------------------------------------- positions
    async def list_positions(self, ctx: AdapterContext, symbol: str | None = None) -> list[BrokerPosition]:
        params = {"symbol": symbol} if symbol else None
        resp = await self._request(ctx, "GET", "/positions", params=params)
        data = self._json_or_error(resp, "positions")
        out = []
        for p in data if isinstance(data, list) else []:
            out.append(BrokerPosition(
                ticket=str(p["ticket"]),
                symbol=p["symbol"],
                side="buy" if p.get("type", 0) == 0 else "sell",
                volume=float(p.get("volume", 0.0)),
                open_price=float(p.get("price_open", 0.0)),
                current_price=float(p.get("price_current", 0.0)),
                sl=float(p["sl"]) if p.get("sl") else None,
                tp=float(p["tp"]) if p.get("tp") else None,
                profit=float(p.get("profit", 0.0)),
                comment=p.get("comment", "") or "",
                magic=str(p.get("magic", "") or ""),
                opened_at=_iso(p.get("time")),
            ))
        return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        resp = await self._request(ctx, "GET", "/orders")
        data = self._json_or_error(resp, "orders")
        type_names = {2: "limit", 3: "limit", 4: "stop", 5: "stop"}
        out = []
        for o in data if isinstance(data, list) else []:
            out.append(BrokerOrder(
                ticket=str(o["ticket"]),
                symbol=o["symbol"],
                side="buy" if o.get("type", 0) in (0, 2, 4) else "sell",
                order_type=type_names.get(o.get("type"), "limit"),
                volume=float(o.get("volume_current", 0.0)),
                price=float(o.get("price_open", 0.0)),
                sl=float(o["sl"]) if o.get("sl") else None,
                tp=float(o["tp"]) if o.get("tp") else None,
                status="placed",
            ))
        return out

    # ---------------------------------------------------------------- trading
    async def place_order(self, ctx: AdapterContext, *, symbol: str, side: str,
                          order_type: str = "market", volume: float,
                          price: float | None = None, sl: float | None = None,
                          tp: float | None = None, deviation: float = 20,
                          comment: str = "", client_order_id: str = "") -> PlaceOrderResult:
        key = (side.lower(), order_type.lower())
        mt5_type = _ORDER_TYPES.get(key)
        if not mt5_type:
            raise BrokerError(f"Unsupported order {side}/{order_type} for MT5", platform="mt5")

        body: dict = {"symbol": symbol, "type": mt5_type, "volume": volume,
                      "deviation": int(deviation)}
        if price is not None and order_type != "market":
            body["price"] = price
        if sl is not None:
            body["sl"] = sl
        if tp is not None:
            body["tp"] = tp
        if client_order_id:
            coid = sanitize_client_order_id(client_order_id)
            body["client_order_id"] = coid
            # the API stores the id as the comment; keep them consistent
            body.setdefault("comment", comment or coid)
        elif comment:
            body["comment"] = comment

        resp = await self._request(ctx, "POST", "/orders", json_body=body)
        data = self._json_or_error(resp, "place order")

        if data.get("duplicate"):
            existing = data.get("existing") or {}
            return PlaceOrderResult(
                ok=True, duplicate=True, detail="duplicate client_order_id",
                order_ticket=str(existing.get("ticket", "")),
                position_ticket=str(existing.get("ticket", "")),
            )

        retcode = data.get("retcode")
        if resp.status_code == 201 or retcode == 10009:          # DONE (market filled)
            return PlaceOrderResult(
                ok=True, order_ticket=str(data.get("order", "")),
                position_ticket=str(data.get("order", "")),
                filled_price=float(data.get("price", 0.0)),
                filled_volume=float(data.get("volume", volume)),
                detail=data.get("comment", ""),
            )
        if retcode == 10008:                                      # PLACED (pending)
            return PlaceOrderResult(
                ok=True, order_ticket=str(data.get("order", "")),
                detail=f"pending placed: {data.get('comment', '')}",
            )
        # any other retcode: broker refused — surface it, do not raise (caller records)
        return PlaceOrderResult(
            ok=False, detail=f"retcode {retcode}: {data.get('comment', 'rejected')}",
        )

    async def close_position(self, ctx: AdapterContext, ticket: str,
                             volume: float | None = None, deviation: float = 20) -> PlaceOrderResult:
        body: dict = {"deviation": int(deviation)}
        if volume is not None:
            body["volume"] = volume
        resp = await self._request(ctx, "DELETE", f"/positions/{ticket}", json_body=body)
        data = self._json_or_error(resp, "close position")
        retcode = data.get("retcode")
        if resp.status_code == 201 or retcode in (10009, 10010):  # DONE or DONE_PARTIAL
            return PlaceOrderResult(
                ok=True, position_ticket=ticket,
                filled_price=float(data.get("price", 0.0)),
                filled_volume=float(data.get("volume", 0.0)),
                detail=data.get("comment", ""),
            )
        return PlaceOrderResult(ok=False, detail=f"retcode {retcode}: {data.get('comment', '')}")

    async def modify_position(self, ctx: AdapterContext, ticket: str,
                              sl: float | None = None, tp: float | None = None) -> PlaceOrderResult:
        body: dict = {}
        if sl is not None:
            body["sl"] = sl
        if tp is not None:
            body["tp"] = tp
        if not body:
            raise BrokerError("modify needs sl and/or tp", platform="mt5")
        resp = await self._request(ctx, "PUT", f"/positions/{ticket}", json_body=body)
        data = self._json_or_error(resp, "modify position")
        retcode = data.get("retcode")
        if resp.status_code == 201 or retcode in (10009, 10010):
            return PlaceOrderResult(ok=True, position_ticket=ticket, detail=data.get("comment", ""))
        return PlaceOrderResult(ok=False, detail=f"retcode {retcode}: {data.get('comment', '')}")

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        resp = await self._request(ctx, "DELETE", f"/orders/{ticket}", json_body={})
        data = self._json_or_error(resp, "cancel order")
        retcode = data.get("retcode")
        if resp.status_code == 201 or retcode == 10009:
            return PlaceOrderResult(ok=True, order_ticket=ticket, detail="canceled")
        return PlaceOrderResult(ok=False, detail=f"retcode {retcode}: {data.get('comment', '')}")

    # ---------------------------------------------------------------- history
    async def get_history_deals(self, ctx: AdapterContext, ts_from: int, ts_to: int) -> list[BrokerDeal]:
        resp = await self._request(ctx, "GET", "/history/deals",
                                   params={"from": int(ts_from), "to": int(ts_to)})
        data = self._json_or_error(resp, "history deals")
        out = []
        for d in data if isinstance(data, list) else []:
            if d.get("type", 0) not in (0, 1):        # skip balance/credit operations
                continue
            out.append(BrokerDeal(
                ticket=str(d["ticket"]),
                symbol=d.get("symbol", ""),
                side="buy" if d.get("type", 0) == 0 else "sell",
                volume=float(d.get("volume", 0.0)),
                price=float(d.get("price", 0.0)),
                profit=float(d.get("profit", 0.0)),
                kind="entry" if d.get("entry", 0) == 0 else "exit",
                ts=_iso(d.get("time_msc") or d.get("time")),
            ))
        return out


def _iso(ts) -> str | None:
    if not ts:
        return None
    try:
        seconds = float(ts)
        if seconds > 1e12:            # msc
            seconds /= 1000.0
        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return None
