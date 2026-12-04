"""Interactive Brokers adapter — via ib_insync (optional dependency).

Connects to IB TWS / IB Gateway through ``ib_insync`` (BSD-2, event-driven
async API around the official TWS socket protocol):

  * paper trading : TWS/gateway API port **7497** (default here)
  * live trading  : port 7496
  * connect       : ``IB().connect(host, port, clientId)`` — the TWS or IB
    Gateway process must be running and "Enable ActiveX and Socket Clients"
    must be on.
  * market data   : ``ib.reqHistoricalData`` / ``reqMktData``
  * orders        : ``ib.placeOrder(contract, Order)``; positions via
    ``ib.positions()``; account via ``ib.accountSummary()``.

``ib_insync`` is in maintenance (community successor: ``ib_async``).  The
import is lazy: when neither package is installed every call raises
``BrokerError`` with install guidance.  Blocking ib_insync calls are pushed to
a worker thread so the async event loop is never blocked.

Credentials (``ctx.credentials``)::

    {"host": "127.0.0.1", "port": 7497, "client_id": 1}
"""
from __future__ import annotations

import asyncio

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

GUIDANCE = (
    "Interactive Brokers requires ib_insync (pip install ib_insync) plus a "
    "running TWS/IB Gateway with API connections enabled — paper port 7497, "
    "live port 7496"
)


def _import_ib():
    try:
        import ib_insync  # noqa: PLC0415 — deliberate lazy import
        return ib_insync
    except ImportError:
        try:
            import ib_async as ib_insync  # type: ignore[no-redef]  # community fork
            return ib_insync
        except ImportError:
            return None


class IBKRAdapter(BrokerAdapter):
    """Interactive Brokers via ib_insync (lazy import, paper-port default)."""

    platform = "ibkr"
    display_name = "Interactive Brokers"

    def _params(self, ctx: AdapterContext) -> tuple[str, int, int]:
        creds = ctx.credentials or {}
        host = str(creds.get("host", "127.0.0.1"))
        port = int(creds.get("port", 7497))          # paper default
        client_id = int(creds.get("client_id", creds.get("clientId", 1)))
        return host, port, client_id

    async def _ib(self, ctx: AdapterContext):
        """Connect (in a worker thread) and return the IB handle."""
        ib = _import_ib()
        if ib is None:
            raise BrokerError(GUIDANCE, platform=self.platform)
        host, port, client_id = self._params(ctx)

        def _connect():
            handle = ib.IB()
            handle.connect(host, port, clientId=client_id, timeout=10)
            return handle

        try:
            return await asyncio.to_thread(_connect)
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001 — broker-side connect failures
            raise BrokerError(
                f"Interactive Brokers connect failed ({host}:{port}): {exc}",
                platform=self.platform,
            ) from exc

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        ib_mod = _import_ib()
        if ib_mod is None:
            raise BrokerError(GUIDANCE, platform=self.platform)
        ib = await self._ib(ctx)

        def _summary():
            rows = ib.accountSummary()
            values = {r.tag: float(r.value) for r in rows if r.tag in
                      ("TotalCashValue", "NetLiquidation", "GrossPositionValue",
                       "Leverage", "Currency")}
            return values

        try:
            values = await asyncio.to_thread(_summary)
        finally:
            await asyncio.to_thread(ib.disconnect)
        return AccountSnapshot(
            login=f"ibkr-{self._params(ctx)[1]}",
            currency="USD",
            balance=values.get("TotalCashValue", 0.0),
            equity=values.get("NetLiquidation", 0.0),
            leverage=max(int(values.get("Leverage", 0) or 0), 1),
            server=f"TWS/Gateway :{self._params(ctx)[1]}",
            company="Interactive Brokers",
        )

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        return await self.test_connection(ctx)

    # ---------------------------------------------------------------- trading
    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        ib_mod = _import_ib()
        if ib_mod is None:
            raise BrokerError(GUIDANCE, platform=self.platform)
        ib = await self._ib(ctx)

        def _positions():
            out = []
            for p in ib.positions():
                qty = float(p.position)
                out.append(BrokerPosition(
                    ticket=f"{p.contract.conId}",
                    symbol=p.contract.symbol,
                    side="buy" if qty >= 0 else "sell",
                    volume=abs(qty),
                    open_price=float(p.avgCost or 0.0),
                    current_price=0.0,
                ))
            return out

        try:
            return await asyncio.to_thread(_positions)
        finally:
            await asyncio.to_thread(ib.disconnect)

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        ib_mod = _import_ib()
        if ib_mod is None:
            raise BrokerError(GUIDANCE, platform=self.platform)
        ib = await self._ib(ctx)

        def _orders():
            out = []
            for trade in ib.openTrades():
                o = trade.order
                out.append(BrokerOrder(
                    ticket=str(o.orderId),
                    symbol=trade.contract.symbol,
                    side="buy" if o.action == "BUY" else "sell",
                    order_type="limit" if o.orderType == "LMT" else "stop",
                    volume=float(o.totalQuantity),
                    price=float(o.lmtPrice or o.auxPrice or 0.0),
                ))
            return out

        try:
            return await asyncio.to_thread(_orders)
        finally:
            await asyncio.to_thread(ib.disconnect)

    async def place_order(
        self, ctx: AdapterContext, *, symbol: str, side: str,
        order_type: str = "market", volume: float,
        price: float | None = None, sl: float | None = None,
        tp: float | None = None, deviation: float = 20,
        comment: str = "", client_order_id: str = "",
    ) -> PlaceOrderResult:
        ib = _import_ib()
        if ib is None:
            raise BrokerError(GUIDANCE, platform=self.platform)
        handle = await self._ib(ctx)

        def _place():
            contract = ib.Stock(symbol, "SMART", "USD")
            order = ib.Order(
                action="BUY" if side.lower() == "buy" else "SELL",
                totalQuantity=volume,
                orderType="LMT" if order_type == "limit" else "MKT",
            )
            if price is not None and order_type == "limit":
                order.lmtPrice = price
            trade = handle.placeOrder(contract, order)
            return trade

        try:
            trade = await asyncio.to_thread(_place)
            return PlaceOrderResult(
                ok=True,
                order_ticket=str(trade.order.orderId),
                filled_volume=volume,
                detail=trade.order.status.status if hasattr(trade.order, "status") else "submitted",
            )
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001
            return PlaceOrderResult(ok=False, detail=f"IBKR place failed: {exc}")
        finally:
            await asyncio.to_thread(handle.disconnect)

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        # partial close = reverse-order for `volume`, else flatten the position
        raise BrokerError(
            "Interactive Brokers close requires a connected TWS/Gateway "
            "(ib_insync) — see docs/integrations", platform=self.platform,
        )

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None,
        tp: float | None = None,
    ) -> PlaceOrderResult:
        raise BrokerError(
            "Interactive Brokers modify requires a connected TWS/Gateway "
            "(ib_insync) — see docs/integrations", platform=self.platform,
        )

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        ib_mod = _import_ib()
        if ib_mod is None:
            raise BrokerError(GUIDANCE, platform=self.platform)
        ib = await self._ib(ctx)

        def _cancel():
            return ib.cancelOrder(int(ticket))

        try:
            await asyncio.to_thread(_cancel)
            return PlaceOrderResult(ok=True, order_ticket=ticket, detail="canceled")
        finally:
            await asyncio.to_thread(ib.disconnect)

    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        raise BrokerError(
            "Interactive Brokers history requires a connected TWS/Gateway "
            "(ib_insync) — see docs/integrations", platform=self.platform,
        )
