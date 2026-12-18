# Live market data — how prices stream in

One motion, any source (§50): every tick passes
`IngestionPipeline.ingest_raw` — the quality gate decides, the ring
keeps the hot window, the rollup closes bars into Postgres, the Redis
bar cache and the Parquet archive in one call. A rejected tick is
quarantined with its evidence wherever it came from.

The feeds themselves live in `backend/app/feeds/`, wired by the app's
lifespan. Which feeds run is an environment decision:

```
FEEDS=demo            # the synthetic ring (paper-first, §35.1) — default
FEEDS=demo,mt5-bridge  # plus live MT5 ticks whenever a terminal attaches
FEEDS=demo,ws          # plus a venue WebSocket feed
FEEDS=demo,mt5-bridge,ws
```

`GET /api/market/feeds` reports each feed's own account of itself —
`live`, `degraded` (running, nothing arriving), `stopped` or `error`,
with its note. The trade screen's top bar renders that status verbatim.

## MT5 (the bridge, §15 / D16)

The MT5 EA connects out to `/bridge/ws` with its terminal id + token
(the fleet registers it). Every tick frame the EA sends rides the bus
at `bridge.terminal.{id}.tick`, and the `mt5-bridge` feed hands it to
the pipeline — symbol mapped through the terminal's own symbol map, an
exact registry name, or nothing (an unnameable tick is counted, never
ingested under a guess).

To use it: register a terminal (`/api/fleet`), run the reference EA
(`sidecar/mt5-ea/`), set `FEEDS=demo,mt5-bridge`, and the MT5 terminal's
prices become the platform's.

## Any venue WebSocket (Match-Trader, TradeLocker, cTrader, a broker)

One generic connector (`feeds/ws.py`), configured entirely by the
environment — wiring a new source is a deployment decision, not a code
change:

```bash
FEED_WS_URL=wss://venue.example/market-data/stream
FEED_WS_TOKEN=<the venue's token / JWT>
FEED_WS_SYMBOLS=EURUSD,GBPUSD,XAUUSD
# the venue's subscribe frame; {symbols} expands to the list above
FEED_WS_SUBSCRIBE='{"action":"subscribe","symbols":{symbols}}'
# how a venue frame becomes a tick: frame_field:tick_field pairs
FEED_WS_MAP=s:symbol,b:bid,a:ask,p:last,t:ts_ms
FEEDS=demo,ws
```

Defaults for the map are `symbol,bid,ask,last,ts_ms,timestamp` (fields
with those names on the frame map to the tick fields of the same
name). Every frame the map cannot name is counted and skipped — the
feed never invents a price or a symbol. Reconnection backs off to 30s
and says so in its status.

Venue specifics worth knowing:

- **Match-Trader** — their market-data socket is provided with prop/broker
  credentials; map their frame's fields (`symbol/bid/ask/timestamp`) via
  `FEED_WS_MAP` and put their subscribe message in `FEED_WS_SUBSCRIBE`.
  Order routing already speaks their REST API (`app/venues/matchtrader.py`).
- **TradeLocker** — the platform's own account JWT authenticates their
  WebSocket; use `FEED_WS_TOKEN` with it. Order routing already speaks
  their REST API (`app/venues/tradelocker.py`).

## The demo ring

Deterministic (a tick is a pure function of `(day, symbol, second)`),
bounded to ±5% of its anchor, and labeled `demo` — it exists so a
paper account has prices to trade against, never to impersonate a
venue. The anchors come from the majors' reference prices and the
registry's own reference price.
