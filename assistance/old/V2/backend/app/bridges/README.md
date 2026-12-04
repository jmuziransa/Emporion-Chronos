# Chronos Bridge — our own MetaTrader 4/5 connectivity

The Chronos Bridge is Emporion-Chronos' **own** MetaTrader 4 / MetaTrader 5
integration (folder `backend/app/bridges/`).  It replaces the reliance on
third-party bridges (mt5-httpapi, DWX-style ZMQ) with a protocol we control
end to end.

**Transport:** localhost HTTP+JSON *polling*.  MQL `WebRequest` can only act
as an HTTP client, so OUR backend is the HTTP server and the EA polls it —
no sockets, no ZMQ, no third-party process between the terminal and the
platform.

```
Emporion backend (FastAPI, /bridges/{mt5|mt4}/v1)
        ▲   1. POST /hello                      every restart / 5 min
        │   2. POST /poll   -> commands[]       every InpPollMs (250 ms)
        │   3. POST /ack    (per command)
        │   4. POST /events (account/positions/orders/deals/order_update)
 EmporionChronos EA (MetaTrader terminal, any chart)
```

Clients inside the platform (`ChronosMT5Client` / `ChronosMT4Client`) never
do an HTTP loopback: they enqueue commands straight into the shared
`ChronosBridgeBackend` (same code the router uses) and wait for the ack.

---

## Endpoints

All endpoints are total: any error is answered `{"ok": false, "error": ...}`
— a broken terminal payload can never take the platform down.  Auth: every
request carries the `X-Chronos-Token` header compared against
`settings.bridge_token` (`EMPORION_BRIDGE_TOKEN`).  When the setting is
empty the bridge runs in **dev mode** and accepts any token (a warning is
logged once — production MUST set the token).

| Method | Path                        | Body / notes |
|---|---|---|
| POST | `/bridges/{platform}/v1/hello`  | hello schema (below) → `{ok, poll_interval_ms, server_time}`; upserts `bridge_terminals` |
| POST | `/bridges/{platform}/v1/poll`   | `{"account_ref"}` → pending `bridge_commands` (status pending→sent); also expires commands past `expires_at` |
| POST | `/bridges/{platform}/v1/ack`    | `{request_id, ok, ticket, retcode, detail, price?, volume?}` → command status `acked`/`failed` + `bridge.event` on the bus |
| POST | `/bridges/{platform}/v1/events` | `{"account_ref", "events": [BridgeEvent...]}` → `bridge_events` rows, terminal snapshot (`bridge_terminals.meta`), broker mirror, `bridge.event` |
| GET  | `/bridges/{platform}/v1/health` | `{ok, platform, terminals: <seen in last 60 s>}` |

## Schemas

**HelloRequest**
```json
{"platform": "mt5", "account_login": "12345678", "broker": "Exness",
 "currency": "USD", "leverage": 200, "symbols": ["EURUSD", "XAUUSD"],
 "timezone_utc_offset": 7200, "terminal_build": 4260}
```

**BridgeCommand** — `price`, `sl`, `tp` are **ABSOLUTE prices** (never
points/pips); `volume` is lots; `expires_at` is an ISO-8601 UTC timestamp
(commands past it are expired on the next poll):
```json
{"id": "...", "request_id": "req-...", "action": "OPEN",
 "symbol": "EURUSD", "side": "buy", "order_type": "market|limit|stop",
 "price": 1.1050, "sl": 1.1000, "tp": 1.1200, "volume": 0.10,
 "ticket": "500001", "close_volume": 0.05, "comment": "ec-...",
 "client_order_id": "ec-...", "expires_at": "2026-02-07T12:00:00+00:00"}
```
Actions: `OPEN | MODIFY | CLOSE | CLOSE_PARTIAL | CLOSE_ALL | SYNC | PING`.

* `MODIFY` needs `ticket` + at least one of `sl`/`tp`.
* `CLOSE` needs `ticket`.  A CLOSE whose ticket refers to a **pending order**
  cancels (deletes) that order — this is how `cancel_pending_order` maps to
  the wire.
* `CLOSE_PARTIAL` needs `ticket` + `close_volume` (lots).
* `CLOSE_ALL` closes the EA's own positions only (magic-number filter) —
  manual trades on the terminal are never touched.

**BridgeEvent**
```json
{"type": "account|positions|orders|deals|order_update", "data": {...}}
```
* `account`: `{login, currency, balance, equity, leverage, server, company}`
* `positions`: `{"positions": [{ticket, symbol, side, volume, open_price,
  sl, tp, current_price, profit, comment, opened_at}]}`
* `orders`: pending orders `{ticket, symbol, side, order_type, volume,
  price, sl, tp, status}`
* `deals`: `{ticket, position_ticket, symbol, side, volume, price, profit,
  kind: entry|exit, ts}`
* `order_update`: partial-close/fill updates `{ticket, volume,
  remaining_volume, status, ts}` (queued from `OnTradeTransaction` on MT5;
  poll-based on MT4)

## UTC policy

Every timestamp on the wire is **UTC ISO-8601** (`TimeGMT()` in the EAs —
not broker-local time).  Position/deal times are converted from broker
server time using the terminal's server⇄GMT offset.  `timezone_utc_offset`
in hello is the broker server offset from UTC **in seconds**.

## Dedup & idempotency

* Every command carries a unique `request_id`; acks reference it, so
  re-acked commands are idempotent (the command row just transitions to its
  final status once).
* `place_order` dedups by `client_order_id` using a module-level ring of
  the **last 512 ids** (one ring per platform): a repeated id returns
  `PlaceOrderResult(duplicate=True)` **without enqueueing** — retries must
  use a fresh id (broker-side dedup semantics).
* Commands past `expires_at` (default: the ack timeout) never execute —
  the poll cycle marks them `expired`.

## Terminal snapshots & the broker mirror

The EAs push snapshots via `/events`; the backend folds them into
`bridge_terminals.meta` (account, positions, orders, deals) — that JSON is
the read model the clients serve `get_account / list_positions /
list_pending_orders / get_history_deals` from, refreshing it with a `SYNC`
command when a terminal has not posted yet.

When a `broker_accounts` row exists with `platform` `chrono_mt5`/`chrono_mt4`
and `login_ref = account_ref`, the backend additionally mirrors into the
core tables (best-effort, all suppressed): `broker_accounts.balance/equity/
currency/last_synced_at` from account events, and the `positions` table from
positions events (upsert by `account_id + broker_ticket`; vanished tickets
are marked closed).

## EA installation

### MetaTrader 5
1. Copy `backend/app/bridges/mt5/ea/EmporionChronos.mq5` to
   `<Data Folder>/MQL5/Experts/` (File → Open Data Folder).
2. **Whitelist the bridge URL**: Tools → Options → Expert Advisors →
   *Allow WebRequest for listed URL* → add e.g. `http://localhost:8000`
   (WebRequest only reaches whitelisted URLs — a hard MetaTrader security
   rule).
3. Compile in MetaEditor (F7).  No external includes: the EA ships its own
   minimal JSON parser.
4. Attach to any chart (symbol/timeframe irrelevant — the EA trades every
   symbol it is commanded to), set `InpToken` to
   `EMPORION_BRIDGE_TOKEN`, `InpSymbolSuffix` to the broker suffix (e.g.
   `.m`), `InpMagic` to taste (default 777001).
5. `InpPollMs` (250 ms default) is the poll cadence; the server may adjust
   it via the hello response `poll_interval_ms`.

### MetaTrader 4
Same steps with `backend/app/bridges/mt4/ea/EmporionChronos.mq4` into
`MQL4/Experts/` (enable *Allow live trading*).  MT4 notes:

* **Netting-style tracking**: the bridge treats MT4 as one netted position
  per symbol; on hedging MT4 brokers each ticket is mirrored individually.
* Volume is **lots**; partial close is `OrderClose` with a reduced lots
  parameter (the remainder usually receives a new ticket — the EA reports
  it in the ack detail and the next positions event).
* No `OnTradeTransaction` in MQL4 — events are purely poll-based.

## Bugs from mt5-httpapi / DWX fixed by design

| Old bridge bug | Chronos Bridge fix |
|---|---|
| **No auth** — mt5-httpapi endpoints reachable by anyone on the host | Shared `X-Chronos-Token` checked on every endpoint (`settings.bridge_token`; dev mode logged loudly when empty) |
| **No reconnect handling** — one failure → retry storm / EA hangs | EA-side backoff: failed WebRequests skip `fail_streak` cycles (cap 20 ≈ 5 s at 250 ms), periodic re-hello every 300 s; server-side commands expire past `expires_at` |
| **Points vs price confusion** (DWX-style SL/TP in points) | `price`/`sl`/`tp` are ABSOLUTE prices everywhere; `deviation` is the only point-based field (slippage) |
| **No dedup** — a resend double-trades | `request_id` idempotency + `client_order_id` ring (512) returning `duplicate=True` without enqueueing |
| **Polling-only, no event push** — state discovered by polling the MT side | EA pushes `account/positions/orders/deals/order_update` events to `/events`; mirror + snapshots stay fresh without polling the terminal |
| **Broker-local timestamps** (DWX/DWX-ZMQ used terminal time) | All timestamps UTC (`TimeGMT()`), position/deal times converted with the server⇄GMT offset |
| **DONE_PARTIAL double-close** (mt5-httpapi closed again on partial) | Partial close is an explicit `CLOSE_PARTIAL` action; the ack reports remaining volume, the client never re-closes |
| **client_order_id charset errors** (mt5-httpapi 1..31 chars `[A-Za-z0-9._:-]`) | `client_order_id` is opaque UTF-8 JSON on our wire; the EA truncates for the broker comment only |
| **Non-JSON error bodies crashed parsers** (nginx HTML pages) | Backend handlers are total (`{"ok": false, "error": ...}`), the EA tolerates malformed payloads (logged once) |

## Files

```
bridges/
├── common/protocol.py     schemas, validation, token check, helpers
├── server.py              ChronosBridgeBackend + create_bridge_server()
├── mt5/client.py          ChronosMT5Client (BrokerAdapter, platform chrono_mt5)
├── mt5/simulator.py       TerminalSimulator — deterministic fake MT5 terminal
├── mt5/ea/EmporionChronos.mq5
├── mt4/client.py          ChronosMT4Client (platform chrono_mt4, netting docs)
├── mt4/simulator.py       TerminalSimulator — netting fake MT4 terminal
└── mt4/ea/EmporionChronos.mq4
```

The simulators execute the SAME backend code path as the HTTP router
(`ChronosBridgeBackend`), so the end-to-end tests (`tests/test_bridges.py`)
prove the full loop — hello → place → poll+execute+ack → partial close →
close → positions synced — without a MetaTrader terminal.
