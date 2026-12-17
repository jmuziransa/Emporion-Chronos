"""The TradeLocker adapter (Plan §45, D31) — REST venue, module map.

Same skeleton as the Match-Trader adapter: the codec is pure and
exhaustively fixture-tested (§45.6), the transport is swappable, and
native rejection codes map onto §45.15's taxonomy. TradeLocker's REST
surface authenticates per-account with a JWT (auth_model jwt_password
on the venue row); the adapter itself only speaks the normalized model."""

from __future__ import annotations

from typing import Any, Mapping

from .base import Capability, Codec, FixtureTransport, VenueAdapter
from .transports import TransportError


class TradeLockerCodec(Codec):
    """TradeLocker's REST shapes <-> the platform's normalized model."""

    ERROR_MAP = {
        "INSUFFICIENT_FUNDS": "insufficient-margin",
        "MARKET_IS_CLOSED": "market-closed",
        "INVALID_PRICE": "invalid-price",
        "INVALID_QUANTITY": "invalid-size",
        "RATE_LIMIT_EXCEEDED": "rate-limited",
        "TOKEN_EXPIRED": "auth-expired",
    }

    def encode_order(self, intent: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "instrument": intent["instrument"],
            "side": intent["side"],
            "quantity": float(intent["quantity"]),
            "orderType": str(intent.get("type", "market")),
            "limitPrice": intent.get("limit_price"),
            "stopPrice": intent.get("stop_price"),
            "clientOrderId": intent.get("client_order_id"),
        }

    def decode_ack(self, response: Mapping[str, Any]) -> dict[str, Any]:
        ok = bool(response.get("success", False))
        out: dict[str, Any] = {"ok": ok}
        if "orderId" in response:
            out["venue_order_id"] = str(response["orderId"])
        if ok:
            out["status"] = "filled" if response.get("averagePrice") is not None else "working"
            if response.get("averagePrice") is not None:
                out["fill"] = {
                    "venue_order_id": str(response.get("orderId")),
                    "instrument": response.get("instrument"),
                    "side": response.get("side"),
                    "qty": float(response.get("filledQuantity", 0.0)),
                    "price": float(response["averagePrice"]),
                    "truth_label": "declared",
                }
        else:
            out["error"] = response.get("message") or "venue rejected"
            out["normalized"] = self.map_error(str(response.get("errorCode", "")))
        return out

    def map_error(self, venue_code: str) -> str:
        if venue_code in self.ERROR_MAP:
            return self.ERROR_MAP[venue_code]
        return f"unknown-{venue_code}" if venue_code else "unknown"


class TradeLockerAdapter(VenueAdapter):
    venue_slug = "tradelocker"
    capability = Capability(
        venue="tradelocker",
        order_types=["market", "limit", "stop"],
        hedging=True,
        oco="native",
        trailing_stops="emulated",
        partial_close=True,
        attached_protections=True,
        depth_stream=False,
        trade_tape=False,
        max_orders_per_day=10_000,
        paper_default=False,
    )

    def __init__(self, transport: FixtureTransport | None = None) -> None:
        self.transport = transport
        self.codec = TradeLockerCodec()

    def connect(self, credentials: Mapping[str, Any]) -> dict[str, Any]:
        if self.transport is None:
            return {"connected": False, "environment": "live",
                    "detail": "no transport wired (fixture tests only until the "
                              "venue connector station ships its HTTP transport)"}
        self.transport.connect()
        return {"connected": True, "environment": "live", "auth_model": "jwt_password"}

    def instruments(self) -> list[dict[str, Any]]:
        return []  # station 3 syncs on first live connect

    def _call(self, method: str, payload: dict) -> dict:
        """One round trip; a transport failure becomes a rejection with
        the §45.15 word — never an exception past the adapter."""
        try:
            return self.transport.call(method, payload)
        except TransportError as exc:
            return {"__transport_error__": str(exc), "__normalized__": exc.normalized}

    def place_order(self, intent: Mapping[str, Any]) -> dict[str, Any]:
        if self.transport is None:
            return {"ok": False, "error": "no transport", "normalized": "unknown"}
        response = self._call("POST /trade/orders", self.codec.encode_order(intent))
        if "__transport_error__" in response:
            return {"ok": False, "error": response["__transport_error__"],
                    "normalized": response["__normalized__"]}
        return self.codec.decode_ack(response)

    def cancel_order(self, venue_order_id: str) -> dict[str, Any]:
        if self.transport is None:
            return {"ok": False, "error": "no transport", "normalized": "unknown"}
        response = self._call(f"DELETE /trade/orders/{venue_order_id}", {})
        if "__transport_error__" in response:
            return {"ok": False, "status": "rejected",
                    "error": response["__transport_error__"],
                    "normalized": response["__normalized__"]}
        ok = bool(response.get("success", False))
        return {"ok": ok, "status": "cancelled" if ok else "rejected",
                "error": None if ok else response.get("message"),
                "normalized": "unknown" if ok else self.codec.map_error(str(response.get("errorCode", "")))}

    def close_position(self, instrument: str) -> dict[str, Any]:  # pragma: no cover
        return {"ok": False, "error": "close by position id (venue rule)",
                "normalized": "venue-rule"}

    def positions(self) -> list[dict[str, Any]]:
        if self.transport is None:
            return []
        response = self._call("GET /trade/positions", {})
        return self._normalize(response if "__transport_error__" not in response else {})

    def history(self, since_ms: int) -> list[dict[str, Any]]:  # pragma: no cover
        return []

    def venue_truth(self) -> dict[str, Any]:
        if self.transport is None:
            return {"positions": [], "orders": [], "truth_label": "inferred"}
        response = self._call("GET /trade/positions", {})
        if "__transport_error__" in response:
            response = {}
        return {"positions": self._normalize(response),
                "orders": [], "truth_label": "declared"}

    @staticmethod
    def _normalize(response: Mapping[str, Any]) -> list[dict[str, Any]]:
        out = []
        for p in response.get("positions", []):
            qty = float(p.get("quantity", 0.0))
            if str(p.get("side", "buy")).lower() == "sell":
                qty = -qty
            out.append({"instrument": p.get("instrument"), "qty": qty,
                        "avg_price": p.get("averagePrice")})
        return out
