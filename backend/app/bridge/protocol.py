"""The bridge protocol (Plan §15, decision D16: WebSocket + JSON).

One JSON message per WebSocket frame, both directions. The terminal's EA
connects IN to the platform (outbound-only from the user's network — no
inbound ports on the user's machine, which is the whole point of the
bridge shape). Every command carries a cmd_id; every response echoes it
as ref — one connection, many interleaved commands, no head-of-line
blocking between order commands and data flows.

Terminal -> platform:
  hello      the handshake: terminal identity + token (auth happens here)
  heartbeat  liveness, on the negotiated interval
  symbols    the terminal's symbol truth (SymbolCache rows)
  positions  a position report (on connect, on change, on request)
  order_ack  a command response: ok / venue error, the ticket
  tick       a quote push for a watched symbol

Platform -> terminal:
  hello_ok     session accepted: heartbeat interval, watch list
  order        a command from the relay: place | cancel | close | modify
  symbols_req  ask for a fresh symbol report
  positions_req  ask for a fresh position report
  watch        the symbols whose ticks the platform wants
  err          a protocol-level error (bad shape, unknown type)
"""

from __future__ import annotations

TERMINAL_MESSAGES = ("hello", "heartbeat", "symbols", "positions", "order_ack", "tick")
PLATFORM_MESSAGES = ("hello_ok", "order", "symbols_req", "positions_req", "watch", "err")
DEFAULT_HEARTBEAT_S = 15

# §45.15's error taxonomy, mapped from MT5's retcodes by the EA and kept
# in the order_ack's `normalized` field
MT5_RETCODE_MAP = {
    10004: "market-closed",      # TRADE_RETCODE_MARKET_CLOSED
    10009: None,                 # TRADE_RETCODE_DONE -> ok
    10013: "invalid-price",      # TRADE_RETCODE_INVALID
    10014: "invalid-price",      # TRADE_RETCODE_INVALID_PRICE
    10015: "invalid-price",      # TRADE_RETCODE_INVALID_SLTP
    10016: "invalid-size",       # TRADE_RETCODE_INVALID_VOLUME
    10017: "market-closed",      # TRADE_RETCODE_MARKET_CLOSED
    10018: "market-closed",      # TRADE_RETCODE_NO_MONEY -> insufficient-margin (10019 below)
    10019: "insufficient-margin",
    10020: "venue-rule",         # TRADE_RETCODE_PRICE_CHANGED
    10021: "rate-limited",       # TRADE_RETCODE_TOO_MANY_REQUESTS
    10027: "auth-expired",       # TRADE_RETCODE_CLIENT_DISABLES
    10028: "venue-rule",
    10030: "venue-rule",         # TRADE_RETCODE_INVALID_FILL
    10031: "venue-rule",         # TRADE_RETCODE_CONNECTION
    10044: "rate-limited",      # TRADE_RETCODE_TOO_MANY_ORDERS
    0: "unknown",
}


def normalize_retcode(retcode: int) -> str:
    return MT5_RETCODE_MAP.get(retcode) or "unknown"
