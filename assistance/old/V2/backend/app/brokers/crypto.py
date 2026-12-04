"""Crypto exchange adapter (CEX) — via ccxt (optional dependency).

One adapter for every centralized exchange ccxt speaks (106 modules:
Binance, Bybit, OKX, Coinbase, Kraken, ...).  ccxt calls are blocking, so they
run in a worker thread (``asyncio.to_thread``) — the async interface stays
non-blocking.  Sandbox/testnet mode is enabled with ``"sandbox": true``.

Credentials (``ctx.credentials``)::

    {"exchange": "binance", "apiKey": "...", "secret": "...", "sandbox": true}

* ``exchange`` defaults to ``binance``; unknown ids raise ``BrokerError``.
* ``sandbox: true`` switches the client to the exchange testnet
  (``set_sandbox_mode(True)``) — the paper-safe default used here.
* spot exchanges have no position list (balance is the position); derivatives
  exchanges expose ``fetch_positions``.

Without ccxt installed every call raises
``BrokerError("ccxt not installed — pip install ccxt")``.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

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

CCXT_INSTALL_HINT = "ccxt not installed — pip install ccxt"


def _import_ccxt():
    try:
        import ccxt  # noqa: PLC0415 — deliberate lazy import
        return ccxt
    except ImportError:
        return None


class CryptoExchangeAdapter(BrokerAdapter):
    """CEX/DEX adapter backed by ccxt (lazy import, sandbox default)."""

    platform = "crypto"
    display_name = "Crypto (CEX/DEX)"

    def _config(self, ctx: AdapterContext) -> dict:
        creds = ctx.credentials or {}
        exchange_id = str(creds.get("exchange", "binance")).strip().lower()
        sandbox = bool(creds.get("sandbox", True))       # paper-safe default
        api_key = str(creds.get("apiKey", creds.get("api_key", ""))).strip()
        secret = str(creds.get("secret", creds.get("secret_key", ""))).strip()
        if not api_key or not secret:
            raise BrokerError(
                "Crypto exchange credentials require 'apiKey' and 'secret' "
                f"(exchange: {exchange_id})", platform=self.platform,
            )
        return {"exchange": exchange_id, "apiKey": api_key, "secret": secret,
                "sandbox": sandbox}

    def _client(self, ctx: AdapterContext):
        """Build a configured ccxt exchange client (or raise BrokerError)."""
        ccxt = _import_ccxt()
        if ccxt is None:
            raise BrokerError(CCXT_INSTALL_HINT, platform=self.platform)
        cfg = self._config(ctx)
        exchange_cls = getattr(ccxt, cfg["exchange"], None)
        if exchange_cls is None:
            raise BrokerError(
                f"Unknown ccxt exchange '{cfg['exchange']}' — see "
                "https://docs.ccxt.com/#/exchanges",
                platform=self.platform,
            )
        client = exchange_cls({
            "apiKey": cfg["apiKey"],
            "secret": cfg["secret"],
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        })
        if cfg["sandbox"]:
            try:
                client.set_sandbox_mode(True)
            except Exception as exc:  # noqa: BLE001 — not every exchange has testnet
                raise BrokerError(
                    f"{cfg['exchange']} has no sandbox/testnet: {exc}",
                    platform=self.platform,
                ) from exc
        return client

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        client = self._client(ctx)

        def _ping():
            client.load_markets()
            return client.fetch_balance()

        try:
            balance = await asyncio.to_thread(_ping)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001 — exchange-side failures
            raise BrokerError(f"crypto test connection failed: {exc}",
                              platform=self.platform) from exc
        return self._snapshot(ctx, balance)

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        client = self._client(ctx)

        def _balance():
            return client.fetch_balance()

        try:
            balance = await asyncio.to_thread(_balance)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BrokerError(f"crypto balance failed: {exc}",
                              platform=self.platform) from exc
        return self._snapshot(ctx, balance)

    @staticmethod
    def _snapshot(ctx: AdapterContext, balance: dict) -> AccountSnapshot:
        total = balance.get("total", {}) if isinstance(balance, dict) else {}
        free = balance.get("free", {}) if isinstance(balance, dict) else {}
        # USD-quoted total across USDT/USD/USDC as a rough equity proxy
        usd = 0.0
        for quote in ("USD", "USDT", "USDC"):
            usd += float(total.get(quote, 0.0) or 0.0)
        exchange = str((ctx.credentials or {}).get("exchange", "binance"))
        return AccountSnapshot(
            login=f"{exchange}-spot",
            currency="USD",
            balance=round(usd, 2),
            equity=round(usd + sum(float(free.get(k, 0.0) or 0.0) for k in ()), 2),
            leverage=1,
            server=f"{exchange} (ccxt, sandbox)",
            company="Crypto Exchange",
        )

    # ---------------------------------------------------------------- trading
    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        client = self._client(ctx)

        def _positions():
            try:
                return client.fetch_positions()
            except Exception:  # noqa: BLE001 — spot exchanges: no positions
                return []

        try:
            positions = await asyncio.to_thread(_positions)
        except BrokerError:
            raise
        out: list[BrokerPosition] = []
        for p in positions or []:
            contracts = float(p.get("contracts", 0.0) or 0)
            if contracts == 0:
                continue
            side = str(p.get("side", "long")).lower()
            out.append(BrokerPosition(
                ticket=str(p.get("id", "")),
                symbol=p.get("symbol", ""),
                side="buy" if side in ("long", "buy") else "sell",
                volume=abs(contracts),
                open_price=float(p.get("entryPrice", p.get("entry_price", 0.0)) or 0),
                current_price=float(p.get("markPrice", 0.0) or 0),
                profit=float(p.get("unrealizedPnl", p.get("unrealized_pnl", 0.0)) or 0),
            ))
        return out

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        client = self._client(ctx)

        def _orders():
            return client.fetch_open_orders()

        try:
            orders = await asyncio.to_thread(_orders)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BrokerError(f"crypto open orders failed: {exc}",
                              platform=self.platform) from exc
        out: list[BrokerOrder] = []
        for o in orders or []:
            otype = str(o.get("type", "limit")).lower()
            out.append(BrokerOrder(
                ticket=str(o.get("id", "")),
                symbol=o.get("symbol", ""),
                side=str(o.get("side", "buy")).lower(),
                order_type="stop" if "stop" in otype else "limit",
                volume=float(o.get("amount", 0.0) or 0),
                price=float(o.get("price", 0.0) or 0),
                status=str(o.get("status", "open")),
            ))
        return out

    async def place_order(
        self, ctx: AdapterContext, *, symbol: str, side: str,
        order_type: str = "market", volume: float,
        price: float | None = None, sl: float | None = None,
        tp: float | None = None, deviation: float = 20,
        comment: str = "", client_order_id: str = "",
    ) -> PlaceOrderResult:
        client = self._client(ctx)

        def _create():
            return client.create_order(
                symbol,                     # 'BTC/USDT'
                order_type,                 # market | limit
                side,                       # buy | sell
                volume,
                price if order_type != "market" else None,
            )

        try:
            order = await asyncio.to_thread(_create)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            return PlaceOrderResult(ok=False, detail=f"ccxt create_order failed: {exc}")
        return PlaceOrderResult(
            ok=True,
            order_ticket=str(order.get("id", "")),
            filled_price=float(order.get("average") or order.get("price") or 0.0),
            filled_volume=float(order.get("filled") or 0.0),
            detail=str(order.get("status", "")),
        )

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        # spot: "closing" = market order for `volume` of the base asset;
        # derivatives: reduce-only order.  ticket = symbol for spot.
        client = self._client(ctx)

        def _close():
            params: dict = {}
            market = client.market(ticket) if hasattr(client, "market") else None
            if market and market.get("spot"):
                amount = volume
                if amount is None:
                    balance = client.fetch_balance()
                    amount = float(balance.get("total", {}).get(
                        market.get("base", ""), 0.0) or 0.0)
                return client.create_order(ticket, "market", "sell", amount)
            params["reduceOnly"] = True
            amount = volume if volume is not None else 0.0
            side = "sell"      # assume long unless the position says otherwise
            positions = client.fetch_positions([ticket])
            for p in positions or []:
                if str(p.get("side", "long")).lower() == "short":
                    side = "buy"
                if amount == 0.0:
                    amount = abs(float(p.get("contracts", 0.0) or 0))
            return client.create_order(ticket, "market", side, amount, None, params)

        try:
            order = await asyncio.to_thread(_close)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            return PlaceOrderResult(ok=False, detail=f"ccxt close failed: {exc}")
        return PlaceOrderResult(
            ok=True,
            position_ticket=ticket,
            filled_volume=float(order.get("filled") or 0.0),
            detail=str(order.get("status", "")),
        )

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None,
        tp: float | None = None,
    ) -> PlaceOrderResult:
        # ccxt: no unified position modify — use create_order with
        # stopLossPrice/takeProfitPrice params on supported exchanges.
        client = self._client(ctx)
        params: dict = {}
        if sl is not None:
            params["stopLossPrice"] = sl
        if tp is not None:
            params["takeProfitPrice"] = tp
        if not params:
            raise BrokerError("modify needs sl and/or tp", platform=self.platform)

        def _modify():
            return client.create_order(ticket, "market", "buy", 0, None, params)

        try:
            await asyncio.to_thread(_modify)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            return PlaceOrderResult(ok=False, detail=f"ccxt modify failed: {exc}")
        return PlaceOrderResult(ok=True, position_ticket=ticket, detail="modified")

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        client = self._client(ctx)

        def _cancel():
            return client.cancel_order(ticket)

        try:
            await asyncio.to_thread(_cancel)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            return PlaceOrderResult(ok=False, detail=f"ccxt cancel failed: {exc}")
        return PlaceOrderResult(ok=True, order_ticket=ticket, detail="canceled")

    # ---------------------------------------------------------------- history
    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        client = self._client(ctx)

        def _deals():
            since = int(ts_from) * 1000
            out: list[BrokerDeal] = []
            for trade in client.fetch_my_trades(None, since, limit=200):
                ts = int(trade.get("timestamp", 0) or 0) / 1000.0
                if ts > ts_to:
                    continue
                out.append(BrokerDeal(
                    ticket=str(trade.get("id", "")),
                    symbol=trade.get("symbol", ""),
                    side=str(trade.get("side", "buy")).lower(),
                    volume=float(trade.get("amount", 0.0) or 0),
                    price=float(trade.get("price", 0.0) or 0),
                    profit=0.0,
                    kind="exit",
                    ts=_iso(trade.get("timestamp")),
                ))
            return out

        try:
            return await asyncio.to_thread(_deals)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BrokerError(f"ccxt trade history failed: {exc}",
                              platform=self.platform) from exc


def _iso(ts) -> str:
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts) / 1000.0,
                                      tz=timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return ""
