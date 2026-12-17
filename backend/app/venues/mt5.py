"""The MT5 adapter (Plan §45, §15) — the eight surfaces over the bridge.

The adapter holds no venue connection of its own: the EA inside the user's
terminal connects IN to the bridge hub (D16), and every adapter call is
a command to that terminal — place/cancel/close through the order
command, positions and truth through position requests, instruments from
the terminal's own symbol report. If the terminal is offline, the adapter
says so in §45.15's vocabulary and the relay records the rejection; it
never simulates a fill for a venue that did not make one (§55.6)."""

from __future__ import annotations

from typing import Any, Mapping

from ..bridge.hub import BridgeHub
from .base import Capability, VenueAdapter


class MT5Adapter(VenueAdapter):
    venue_slug = "mt5"
    capability = Capability(
        venue="mt5",
        order_types=["market", "limit", "stop", "stop_limit"],
        hedging=True,              # MT5 is hedging by default; netting
        oco="native",              # MT5 does OCO server-side (OCO groups)
        trailing_stops="native",
        partial_close=True,
        attached_protections=True,  # SL/TP ride the order natively
        depth_stream=False,
        trade_tape=False,
        max_orders_per_day=10_000,
        paper_default=False,
    )

    def __init__(self, hub: BridgeHub, terminal_id: int) -> None:
        self.hub = hub
        self.terminal_id = terminal_id

    # -- station 1 (§45.1): the session is the terminal's bridge connection

    def connect(self, credentials: Mapping[str, Any]) -> dict[str, Any]:
        online = self.hub.is_online(self.terminal_id)
        return {"connected": online, "environment": "bridge",
                "auth_model": "terminal-token",
                "detail": None if online else "terminal not connected to the bridge"}

    # -- station 2 (§45.2): the terminal's symbol report

    def instruments(self) -> list[dict[str, Any]]:
        session = self.hub.session(self.terminal_id)
        if session is None:
            return []
        return [dict(row) for row in session.symbols.values()]

    # -- station 3 (§45.3): platform symbol -> the terminal's own name

    def _mt5_symbol(self, instrument: str) -> str:
        return self.hub.mt5_symbol_for(self.terminal_id, instrument) or instrument

    def _platform_symbol(self, mt5_symbol: str) -> str:
        return self.hub.platform_symbol_for(self.terminal_id, mt5_symbol) or mt5_symbol

    # -- station 4 (§45.4): the command path

    def place_order(self, intent: Mapping[str, Any]) -> dict[str, Any]:
        if not self.hub.is_online(self.terminal_id):
            return {"ok": False, "error": "terminal not connected to the bridge",
                    "normalized": "market-closed"}
        response = self.hub.send_and_wait(self.terminal_id, {
            "type": "order", "action": "place",
            "symbol": self._mt5_symbol(str(intent["instrument"])),
            "side": str(intent["side"]), "volume": float(intent["quantity"]),
            "order_type": str(intent.get("type", "market")),
            "limit_price": intent.get("limit_price"), "stop_price": intent.get("stop_price"),
            "client_order_id": intent.get("client_order_id"),
        })
        if not response.get("ok"):
            return {"ok": False, "error": response.get("error") or "venue rejected",
                    "normalized": response.get("normalized", "unknown")}
        fill = response.get("fill")
        return {"ok": True, "status": "filled" if fill else str(response.get("status", "working")),
                "venue_order_id": response.get("ticket"),
                "fill": {"venue_order_id": response.get("ticket"),
                         "instrument": str(intent["instrument"]),
                         "side": str(intent["side"]),
                         "qty": float(fill.get("qty", intent["quantity"])),
                         "price": float(fill.get("price", 0.0)),
                         "truth_label": "declared"} if fill else None,
                "truth_label": "declared"}

    def cancel_order(self, venue_order_id: str) -> dict[str, Any]:
        if not self.hub.is_online(self.terminal_id):
            return {"ok": False, "error": "terminal not connected to the bridge",
                    "normalized": "market-closed"}
        response = self.hub.send_and_wait(self.terminal_id, {
            "type": "order", "action": "cancel", "ticket": venue_order_id})
        return {"ok": bool(response.get("ok")),
                "status": "cancelled" if response.get("ok") else "rejected",
                "error": response.get("error"),
                "normalized": response.get("normalized", "unknown")}

    def close_position(self, instrument: str) -> dict[str, Any]:
        if not self.hub.is_online(self.terminal_id):
            return {"ok": False, "error": "terminal not connected to the bridge",
                    "normalized": "market-closed"}
        response = self.hub.send_and_wait(self.terminal_id, {
            "type": "order", "action": "close",
            "symbol": self._mt5_symbol(instrument)})
        return {"ok": bool(response.get("ok")), "error": response.get("error"),
                "normalized": response.get("normalized", "unknown")}

    # -- station 5 (§45.5): the terminal's reports

    def _request_positions(self) -> list[dict[str, Any]]:
        response = self.hub.send_and_wait(self.terminal_id, {"type": "positions_req"})
        if not response.get("ok"):
            return []
        return response.get("positions", [])

    def positions(self) -> list[dict[str, Any]]:
        return self._normalize_positions(self._request_positions())

    def history(self, since_ms: int) -> list[dict[str, Any]]:  # pragma: no cover - Phase 2's ledger sync
        return []

    def _normalize_positions(self, raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for p in raw:
            qty = float(p.get("volume", 0.0))
            if str(p.get("type", "buy")).lower() in ("sell", "1"):
                qty = -qty
            out.append({"instrument": self._platform_symbol(str(p.get("mt5_symbol", ""))),
                        "qty": qty, "avg_price": p.get("price_open")})
        return out

    # -- station 6 (§45.5, §55.1): the terminal's own books are the truth

    def venue_truth(self) -> dict[str, Any]:
        return {"positions": self._normalize_positions(self._request_positions()),
                "orders": [],
                "truth_label": "declared"}    # the terminal reports MT5's own state
