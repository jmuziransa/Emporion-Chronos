"""DWX compatibility — migration table from Darwinex bridges to Chronos Bridge.

Facts (integration matrix):
* ``dwx-zeromq-connector`` — ARCHIVED (v2.0.1, BSD-3). MQL4 EA + ZeroMQ
  (PUSH 32768 / PULL 32769 / PUB 32770), semicolon-framed commands
  (``TRADE;ACTION;TYPE;SYMBOL;PRICE;SL;TP;COMMENT;LOTS;MAGIC;TICKET``),
  SL/TP in POINTS, single-quote pseudo-JSON, no auth, no reconnect, no
  request IDs, no dedup, broker-local timestamps, SNDHWM/RCVHWM=1 drops.
* ``dwxconnect`` — active successor, file-based JSON (50 rotating
  ``DWX_Commands_<n>.txt``, ``DWX_Messages.txt``, ``DWX_Market_Data.txt``,
  ``DWX_Bar_Data.txt``, ``DWX_Historic_Data.txt``, ``DWX_Orders_Stored.txt``).
  Simpler but ms-level polling and the same no-auth/no-reconnect model.

Our Chronos Bridge (``backend/app/bridges/``) supersedes both: localhost
HTTP+JSON polling (MQL ``WebRequest``), shared-secret token, request IDs +
dedup ring buffer, absolute SL/TP prices, UTC timestamps, event push.
The table below maps DWX vocabulary onto our bridge commands so migrating
EAs/strategies is mechanical.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "dwxconnect",
    "repo": "darwinex/dwxconnect (successor) + darwinex/dwx-zeromq-connector (archived)",
    "license": "BSD-3 (both)",
    "language": "MQL4/MQL5 + Python/.NET/Java clients",
    "integration": {
        "type": "concepts — migration path to our Chronos Bridge",
        "effort": "medium",
        "priority": "P0 (bridge shipped)",
    },
    "install": "none — Emporion-Chronos ships its own bridge",
}

# DWX -> Chronos Bridge migration table (method names the Python API renames)
MIGRATION_TABLE: dict[str, dict[str, str]] = {
    # old DWX python-client method        -> {chronos: ..., bridge_command: ...}
    "_DWX_MTX_NEW_TRADE_(order_dict)": {
        "chronos": "brokers.mt5/mt4 client place_order",
        "bridge_command": "OPEN"},
    "_DWX_MTX_MODIFY_TRADE_BY_TICKET_(ticket, SL, TP)": {
        "chronos": "modify_position(ticket, sl, tp)",
        "bridge_command": "MODIFY (absolute prices, not points)"},
    "_DWX_MTX_CLOSE_TRADE_BY_TICKET_(ticket)": {
        "chronos": "close_position(ticket)",
        "bridge_command": "CLOSE"},
    "_DWX_MTX_CLOSE_PARTIAL_BY_TICKET_(ticket, lots)": {
        "chronos": "close_position(ticket, volume)",
        "bridge_command": "CLOSE_PARTIAL"},
    "_DWX_MTX_CLOSE_TRADES_BY_MAGIC_(magic)": {
        "chronos": "close via copier/strategy scope",
        "bridge_command": "CLOSE_ALL + client filter"},
    "_DWX_MTX_CLOSE_ALL_TRADES_()": {
        "chronos": "close_all (risk engine)",
        "bridge_command": "CLOSE_ALL"},
    "_DWX_MTX_GET_ALL_OPEN_TRADES_()": {
        "chronos": "list_positions(ctx)",
        "bridge_command": "SYNC / events push (mirror tables)"},
    "_DWX_MTX_SEND_HIST_REQUEST_(...)": {
        "chronos": "data engine candles",
        "bridge_command": "events /bars (file channel for bulk)"},
    "_DWX_MTX_SEND_TRACKPRICES_REQUEST_(...)": {
        "chronos": "data engine quotes",
        "bridge_command": "events quote stream"},
    "_DWX_MTX_SEND_TRACKRATES_REQUEST_(...)": {
        "chronos": "data engine candles subscribe",
        "bridge_command": "events bar stream"},
    "HEARTBEAT": {
        "chronos": "bridge /health + terminal last_seen",
        "bridge_command": "PING / HELLO announce"},
    "HELLO;<ClientID>": {
        "chronos": "POST /bridges/{platform}/v1/hello (terminal registry)",
        "bridge_command": "HELLO"},
}

# what the Chronos Bridge FIXES (from the DWX weaknesses list)
FIXES: dict[str, str] = {
    "no auth": "X-Chronos-Token shared secret + localhost bind",
    "no request IDs": "uuid request_id echoed in acks",
    "no dedup": "client_order_id ring buffer (last 1000) on the EA side",
    "SL/TP points ambiguity": "absolute prices everywhere",
    "single-quote pseudo-JSON": "strict JSON both directions",
    "no reconnect": "EA re-HELLOs; server keeps terminal sessions + desired state",
    "broker-local timestamps": "UTC ISO-8601 + explicit tz offset in HELLO",
    "HWM drops under load": "HTTP polling with server-side queue + statuses",
    "no order status events": "POST /events pushes order_update incl. partials",
}
