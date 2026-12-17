"""The Match-Trader adapter (Plan §45, D31) — REST venue, module map.

The transport is the only piece that knows the venue's wire format
exists: production wires an HTTP transport; tests wire §45.6's fixture
transport with recorded request/response pairs, which is what makes the
codec exhaustively testable without a live account. The codec maps the
venue's native rejection codes onto §45.15's taxonomy and keeps the
native code in the audit record (unmapped codes surface verbatim with
an unknown- prefix so the table grows as traffic teaches it)."""

from __future__ import annotations

from typing import Any, Mapping

from .base import Capability, Codec, FixtureTransport, VenueAdapter
from .transports import TransportError


class MatchTraderCodec(Codec):
    """Match-Trader's REST shapes (v2) <-> the platform's normalized model."""

    # §45.15: native reason -> platform taxonomy
    ERROR_MAP = {
        "NOT_ENOUGH_MONEY": "insufficient-margin",
        "MARKET_CLOSED": "market-closed",
        "INVALID_PRICE": "invalid-price",
        "INVALID_VOLUME": "invalid-size",
        "TOO_MANY_ORDERS": "rate-limited",
        "SESSION_EXPIRED": "auth-expired",
    }

    def encode_order(self, intent: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "symbol": intent["instrument"],
            "side": intent["side"].upper(),
            "volume": float(intent["quantity"]),
            "orderType": str(intent.get("type", "market")).upper(),
            "price": intent.get("limit_price") or intent.get("stop_price"),
            "clientTag": intent.get("client_order_id"),
        }

    def decode_ack(self, response: Mapping[str, Any]) -> dict[str, Any]:
        ok = response.get("status") in ("OK", "FILLED", "PLACED")
        out: dict[str, Any] = {"ok": bool(ok)}
        if "ticket" in response:
            out["venue_order_id"] = str(response["ticket"])
        if ok:
            out["status"] = "filled" if response.get("fillPrice") is not None else "working"
            if response.get("fillPrice") is not None:
                out["fill"] = {
                    "venue_order_id": str(response.get("ticket")),
                    "instrument": response.get("symbol"),
                    "side": str(response.get("side", "")).lower() or None,
                    "qty": float(response.get("filledVolume", response.get("volume", 0.0))),
                    "price": float(response["fillPrice"]),
                    "truth_label": "declared",
                }
        else:
            out["error"] = response.get("message") or "venue rejected"
            out["normalized"] = self.map_error(str(response.get("reasonCode", "")))
        return out

    def map_error(self, venue_code: str) -> str:
        if venue_code in self.ERROR_MAP:
            return self.ERROR_MAP[venue_code]
        return f"unknown-{venue_code}" if venue_code else "unknown"


class MatchTraderAdapter(VenueAdapter):
    venue_slug = "matchtrader"
    capability = Capability(
        venue="matchtrader",
        order_types=["market", "limit", "stop"],
        hedging=False,               # Match-Trader nets by default
        oco="emulated",
        trailing_stops="native",
        partial_close=True,
        attached_protections=False,
        depth_stream=False,
        trade_tape=False,
        max_orders_per_day=10_000,
        paper_default=False,
    )

    def __init__(self, transport: FixtureTransport | None = None) -> None:
        self.transport = transport
        self.codec = MatchTraderCodec()

    def connect(self, credentials: Mapping[str, Any]) -> dict[str, Any]:
        if self.transport is None:
            return {"connected": False, "environment": "live",
                    "detail": "no transport wired (fixture tests only until the "
                              "venue connector station ships its HTTP transport)"}
        self.transport.connect()
        return {"connected": True, "environment": "live", "auth_model": "token"}

    def instruments(self) -> list[dict[str, Any]]:
        return []  # station 3 syncs from the venue on first live connect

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
        response = self._call("POST /api/v2/trade/order", self.codec.encode_order(intent))
        if "__transport_error__" in response:
            return {"ok": False, "error": response["__transport_error__"],
                    "normalized": response["__normalized__"]}
        return self.codec.decode_ack(response)

    def cancel_order(self, venue_order_id: str) -> dict[str, Any]:
        if self.transport is None:
            return {"ok": False, "error": "no transport", "normalized": "unknown"}
        response = self._call("POST /api/v2/trade/cancel",
                                       {"ticket": int(venue_order_id)})
        if "__transport_error__" in response:
            return {"ok": False, "status": "rejected",
                    "error": response["__transport_error__"],
                    "normalized": response["__normalized__"]}
        ok = response.get("status") == "OK"
        return {"ok": ok, "status": "cancelled" if ok else "rejected",
                "error": None if ok else response.get("message"),
                "normalized": "unknown" if ok else self.codec.map_error(str(response.get("reasonCode", "")))}

    def close_position(self, instrument: str) -> dict[str, Any]:  # pragma: no cover
        return {"ok": False, "error": "close by position id (venue rule)",
                "normalized": "venue-rule"}

    def positions(self) -> list[dict[str, Any]]:
        if self.transport is None:
            return []
        response = self._call("GET /api/v2/account/positions", {})
        return self._normalize(response if "__transport_error__" not in response else {})

    def history(self, since_ms: int) -> list[dict[str, Any]]:  # pragma: no cover
        return []

    def venue_truth(self) -> dict[str, Any]:
        if self.transport is None:
            return {"positions": [], "orders": [], "truth_label": "inferred"}
        response = self._call("GET /api/v2/account/positions", {})
        if "__transport_error__" in response:
            response = {}
        return {"positions": self._normalize(response), "orders": [],
                "truth_label": "declared"}

    @staticmethod
    def _normalize(response: Mapping[str, Any]) -> list[dict[str, Any]]:
        out = []
        for p in response.get("positions", []):
            qty = float(p.get("volume", 0.0))
            if str(p.get("side", "buy")).lower() == "sell":
                qty = -qty
            out.append({"instrument": p.get("symbol"), "qty": qty,
                        "avg_price": p.get("avgPrice")})
        return out
