"""ccxt bridge — unified crypto data + sandbox trading via ccxt.

``CcxtBridge(exchange_id)`` builds a ccxt client (lazy import) and exposes:

* ``ohlcv(symbol, timeframe)``       — candles via ``fetch_ohlcv``
* ``market_buy/market_sell(...)``    — orders via ``create_order``

Sandbox/testnet is enabled by default (``set_sandbox_mode(True)``) — the
paper-safe path.  Without ccxt installed every call raises
``AdapterUnavailable("pip install ccxt")``.  The ``crypto`` broker adapter
(``app/brokers/crypto.py``) shares the same ccxt core for account trading.
"""
from __future__ import annotations

import asyncio
from typing import Any

from . import AdapterUnavailable

INSTALL_HINT = "pip install ccxt"


def available() -> bool:
    try:
        import ccxt  # noqa: F401, PLC0415
        return True
    except ImportError:
        return False


def _client(exchange_id: str, api_key: str = "", secret: str = "",
            sandbox: bool = True):
    try:
        import ccxt  # noqa: PLC0415 — deliberate lazy import
    except ImportError as exc:
        raise AdapterUnavailable(
            f"ccxt not installed — {INSTALL_HINT}") from exc
    exchange_cls = getattr(ccxt, exchange_id, None)
    if exchange_cls is None:
        raise AdapterUnavailable(
            f"unknown ccxt exchange '{exchange_id}' — see docs.ccxt.com")
    opts: dict[str, Any] = {"enableRateLimit": True}
    if api_key and secret:
        opts.update({"apiKey": api_key, "secret": secret})
    client = exchange_cls(opts)
    if sandbox:
        client.set_sandbox_mode(True)
    return client


class CcxtBridge:
    """Thin async wrapper over a ccxt exchange client."""

    def __init__(self, exchange_id: str = "binance", api_key: str = "",
                 secret: str = "", sandbox: bool = True):
        self.exchange_id = exchange_id
        self._api_key = api_key
        self._secret = secret
        self._sandbox = sandbox

    def _c(self):
        return _client(self.exchange_id, self._api_key, self._secret, self._sandbox)

    # ---------------------------------------------------------------- data
    async def ohlcv(self, symbol: str, timeframe: str = "1h",
                    limit: int = 300) -> list[dict[str, Any]]:
        """Candles as ``{"ts","open","high","low","close","volume"}`` dicts."""
        client = self._c()

        def _fetch():
            return client.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)

        rows = await asyncio.to_thread(_fetch)
        return [
            {"ts": str(c[0]), "open": float(c[1]), "high": float(c[2]),
             "low": float(c[3]), "close": float(c[4]), "volume": float(c[5])}
            for c in (rows or []) if c and len(c) >= 6
        ]

    # ---------------------------------------------------------------- trading
    async def market_buy(self, symbol: str, amount: float) -> dict[str, Any]:
        return await self._market(symbol, "buy", amount)

    async def market_sell(self, symbol: str, amount: float) -> dict[str, Any]:
        return await self._market(symbol, "sell", amount)

    async def _market(self, symbol: str, side: str, amount: float) -> dict[str, Any]:
        client = self._c()

        def _create():
            return client.create_order(symbol, "market", side, amount)

        order = await asyncio.to_thread(_create)
        return {
            "id": str(order.get("id", "")),
            "symbol": order.get("symbol", symbol),
            "side": side,
            "price": float(order.get("average") or order.get("price") or 0.0),
            "filled": float(order.get("filled") or 0.0),
            "status": order.get("status", ""),
        }
