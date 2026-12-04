"""Chronos Bridge protocol — shared schemas, validation and auth.

The bridge is a *pull* protocol: MetaTrader terminals (via the
EmporionChronos EA) poll OUR HTTP server because MQL `WebRequest` can only
act as an HTTP client.  All prices in commands are ABSOLUTE prices (never
points/pips — a bug class inherited from DWX-style bridges).  All timestamps
are UTC ISO-8601 strings.

Schemas (see bridges/README.md for the full protocol doc):

  BridgeCommand  {"id", "request_id", "action", "symbol", "side", "order_type",
                  "price", "sl", "tp", "volume", "ticket", "close_volume",
                  "comment", "client_order_id", "expires_at"}
  BridgeEvent    {"type": "account|positions|orders|deals|order_update", "data"}
  HelloRequest   {"platform", "account_login", "broker", "currency", "leverage",
                  "symbols": [...], "timezone_utc_offset", "terminal_build"}

Auth: every EA request carries the ``X-Chronos-Token`` header, compared to
``settings.bridge_token``.  When the setting is empty the bridge runs in
*dev mode* and accepts any token (a warning is logged) — production MUST set
the token.
"""
from __future__ import annotations

import logging
import uuid
from typing import Any

from ...config import settings
from ...database import now

log = logging.getLogger("emporion.bridges")

# canonical enumerations ------------------------------------------------------
ACTIONS = ("OPEN", "MODIFY", "CLOSE", "CLOSE_PARTIAL", "CLOSE_ALL", "SYNC", "PING")
SIDES = ("buy", "sell")
ORDER_TYPES = ("market", "limit", "stop")
EVENT_TYPES = ("account", "positions", "orders", "deals", "order_update")
PLATFORMS = ("mt5", "mt4")

# broker_accounts.platform values served by the bridge
BROKER_PLATFORM = {"mt5": "chrono_mt5", "mt4": "chrono_mt4"}

TOKEN_HEADER = "X-Chronos-Token"


def new_request_id() -> str:
    """Fresh unique request id (also used as idempotency key)."""
    return f"req-{uuid.uuid4().hex}"


def normalize_command(cmd: dict[str, Any]) -> dict[str, Any]:
    """Coerce raw input into a clean BridgeCommand dict (unknown keys kept)."""
    out: dict[str, Any] = dict(cmd or {})
    out.setdefault("id", uuid.uuid4().hex)
    out.setdefault("request_id", new_request_id())
    for key in ("action", "symbol", "side", "order_type", "comment",
                "client_order_id", "ticket"):
        val = out.get(key)
        out[key] = "" if val is None else str(val)
    for key in ("price", "sl", "tp", "volume", "close_volume"):
        val = out.get(key)
        try:
            out[key] = float(val) if val is not None else None
        except (TypeError, ValueError):
            out[key] = None
    if not out.get("expires_at"):
        out["expires_at"] = None
    return out


def validate_command(cmd: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate a BridgeCommand.  Returns ``(ok, errors)``.

    Rules:
      * action must be one of ACTIONS
      * OPEN needs symbol/side/order_type/volume>0; limit+stop need price>0
      * side in (buy, sell); order_type in (market, limit, stop)
      * MODIFY needs a ticket and at least one of sl/tp
      * CLOSE needs a ticket
      * CLOSE_PARTIAL needs a ticket and close_volume>0
      * CLOSE_ALL / SYNC / PING carry no extra requirements
    """
    errors: list[str] = []
    c = normalize_command(cmd)

    action = c["action"]
    if not action:
        errors.append("action is required")
    elif action not in ACTIONS:
        errors.append(f"unknown action '{action}' (expected one of {', '.join(ACTIONS)})")

    def _num(key: str) -> float | None:
        v = c.get(key)
        return v if isinstance(v, (int, float)) else None

    if action == "OPEN":
        if not c["symbol"]:
            errors.append("OPEN requires symbol")
        if c["side"] not in SIDES:
            errors.append(f"OPEN requires side in {SIDES}")
        if c["order_type"] not in ORDER_TYPES:
            errors.append(f"OPEN requires order_type in {ORDER_TYPES}")
        vol = _num("volume")
        if vol is None or vol <= 0:
            errors.append("OPEN requires volume > 0")
        if c["order_type"] in ("limit", "stop"):
            price = _num("price")
            if price is None or price <= 0:
                errors.append(f"{c['order_type']} orders require price > 0")
    elif action == "MODIFY":
        if not c["ticket"]:
            errors.append("MODIFY requires ticket")
        if _num("sl") is None and _num("tp") is None:
            errors.append("MODIFY requires sl and/or tp (absolute prices)")
    elif action == "CLOSE":
        if not c["ticket"]:
            errors.append("CLOSE requires ticket")
    elif action == "CLOSE_PARTIAL":
        if not c["ticket"]:
            errors.append("CLOSE_PARTIAL requires ticket")
        cv = _num("close_volume")
        if cv is None or cv <= 0:
            errors.append("CLOSE_PARTIAL requires close_volume > 0")

    # generic sanity: numeric fields must be positive when present
    for key in ("volume", "close_volume", "price", "sl", "tp"):
        v = _num(key)
        if v is not None and v <= 0:
            errors.append(f"{key} must be > 0")

    return (not errors, errors)


def validate_event(evt: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate a BridgeEvent ``{"type", "data"}``."""
    errors: list[str] = []
    if not isinstance(evt, dict):
        return False, ["event must be an object"]
    if evt.get("type") not in EVENT_TYPES:
        errors.append(f"unknown event type '{evt.get('type')}'")
    if "data" not in evt:
        errors.append("event requires 'data'")
    return (not errors), errors


def check_token(provided: str | None, expected: str | None = None) -> tuple[bool, bool]:
    """Check the ``X-Chronos-Token`` header.  Returns ``(ok, dev_mode)``.

    * expected token configured  -> strict comparison
    * expected token empty       -> dev mode: allow everything, log a warning
      once per process (production MUST set ``EMPORION_BRIDGE_TOKEN``).
    """
    if expected is None:
        expected = getattr(settings, "bridge_token", "")
    if not expected:
        if not getattr(check_token, "_warned", False):
            log.warning(
                "Chronos Bridge running in DEV mode: settings.bridge_token is empty, "
                "any terminal token is accepted. Set EMPORION_BRIDGE_TOKEN in production."
            )
            check_token._warned = True  # type: ignore[attr-defined]
        return True, True
    return (provided or "") == expected, False


def utcnow() -> str:
    """UTC ISO-8601 timestamp (matches database.now format)."""
    return now()


def expires_in(seconds: float) -> str:
    """ISO timestamp `seconds` into the future (command TTL)."""
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat(timespec="seconds")
