"""Alpaca REST client — optional accelerated client for the Alpaca broker.

``AlpacaREST(base, key, secret)`` speaks the same REST surface as
``app/brokers/alpaca.py`` (paper endpoint by default) and returns plain
dicts.  When ``alpaca-py`` is installed the caller may prefer SDK objects —
this client stays dependency-free (httpx only) so it always works.

Auth headers: ``APCA-API-KEY-ID`` + ``APCA-API-SECRET-KEY``.
"""
from __future__ import annotations

from typing import Any

import httpx

PAPER_BASE = "https://paper-api.alpaca.markets"


def available() -> bool:
    return True      # httpx is a base dependency — this client always works


class AlpacaREST:
    """Small async REST client for Alpaca trading (paper default)."""

    def __init__(self, base_url: str = PAPER_BASE, key: str = "", secret: str = "",
                 client: httpx.AsyncClient | None = None):
        self.base = base_url.rstrip("/")
        self._headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        self._client = client

    def _ok(self, key: str, secret: str) -> None:
        if not key or not secret:
            from . import AdapterUnavailable
            raise AdapterUnavailable(
                "Alpaca credentials missing — set key_id/secret_key "
                "(paper keys from https://app.alpaca.markets)")

    async def _get(self, path: str, params: dict | None = None) -> dict | list:
        if self._client is not None:
            resp = await self._client.get(f"{self.base}{path}",
                                          headers=self._headers, params=params)
        else:
            async with httpx.AsyncClient(timeout=15) as ac:
                resp = await ac.get(f"{self.base}{path}", headers=self._headers,
                                    params=params)
        resp.raise_for_status()
        return resp.json()

    async def _post(self, path: str, body: dict) -> dict:
        if self._client is not None:
            resp = await self._client.post(f"{self.base}{path}",
                                           headers=self._headers, json=body)
        else:
            async with httpx.AsyncClient(timeout=15) as ac:
                resp = await ac.post(f"{self.base}{path}", headers=self._headers,
                                     json=body)
        resp.raise_for_status()
        return resp.json()

    # ---------------------------------------------------------------- api
    async def account(self) -> dict[str, Any]:
        self._ok(self._headers["APCA-API-KEY-ID"], self._headers["APCA-API-SECRET-KEY"])
        return await self._get("/v2/account")

    async def positions(self) -> list[dict[str, Any]]:
        self._ok(self._headers["APCA-API-KEY-ID"], self._headers["APCA-API-SECRET-KEY"])
        data = await self._get("/v2/positions")
        return data if isinstance(data, list) else []

    async def orders(self, status: str = "open") -> list[dict[str, Any]]:
        self._ok(self._headers["APCA-API-KEY-ID"], self._headers["APCA-API-SECRET-KEY"])
        data = await self._get("/v2/orders", params={"status": status})
        return data if isinstance(data, list) else []

    async def place(self, symbol: str, qty: float, side: str,
                    order_type: str = "market",
                    limit_price: float | None = None) -> dict[str, Any]:
        self._ok(self._headers["APCA-API-KEY-ID"], self._headers["APCA-API-SECRET-KEY"])
        body: dict[str, Any] = {
            "symbol": symbol.upper(), "qty": qty, "side": side.lower(),
            "type": order_type, "time_in_force": "day",
        }
        if limit_price is not None and order_type == "limit":
            body["limit_price"] = limit_price
        return await self._post("/v2/orders", body)
