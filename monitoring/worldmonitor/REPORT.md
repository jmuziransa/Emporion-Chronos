# WorldMonitor — integration analysis (REPORT)

> This is the one file the platform adds inside the vendored tree, per Master
> Plan §16.3 and Appendix H D52: the tree itself is byte-for-byte upstream
> (koala73/worldmonitor, AGPL-3.0, v2.11.9, pinned at mirror commit `502a3b8`
> from jmuziransa/worldmonitor), and this report is the only platform-authored
> file inside the folder. No file of the vendored tree is ever modified; updates
> come only from re-syncing the mirror and re-pinning.

## What it is

A real-time global-intelligence dashboard: a 3D globe and WebGL flat map with
roughly two hundred panels — conflict, maritime, aviation, cyber, climate
layers; OSINT digests in 27 languages, sanctions, unrest, earthquakes,
outages, shipping chokepoints; and a market radar (indices, commodities, FX,
crypto, and a composite fear-and-greed gauge).

## How the platform deploys it (the monitor compose profile on ONE)

Four containers on the prod host, within the 8 GB RAM envelope (~2 GB budget):

| Container | Role |
| --- | --- |
| worldmonitor app | the nginx static build plus the Node API sidecar |
| redis | 256 MB LRU |
| redis-rest | the Upstash-compatible REST proxy the API reads |
| relay | seeds market, commodity, and crypto quotes from keyless public sources (Yahoo Finance chart endpoints, CoinGecko) every 15 minutes by default |

Mapped to host port **3080**. Four operator-generated secrets are required at
start: `REDIS_PASSWORD`, `REDIS_TOKEN`, `WM_SESSION_SECRET`,
`RELAY_SHARED_SECRET`.

## How the platform wires it (thin by design)

- **Display:** the dashboard's Monitoring section embeds the project's
  official iframe surface (`/embed`) at `/dashboard/monitoring`, with the embed
  URL as configuration (`NEXT_PUBLIC_MONITOR_EMBED_URL`). The full dashboard
  stays reachable on its own port.
- **Data:** the Market section's quote panels read the instance's keyless
  market endpoints — `list-market-quotes`, `list-commodity-quotes`,
  `list-crypto-quotes`, `get-fear-greed-index` — through a server-side
  same-origin proxy that caches for five minutes (matching the relay's seed
  cadence, far under the endpoints' 60 req/min anonymous limit). The proxy
  falls back to the same public sources the relay uses when the instance is
  down. Same-origin is required: the project pins browser CORS to its own
  domain, so the frontend never calls the instance directly.
- **Variant:** the platform runs the full variant (one of six the project
  builds from one codebase: full, tech, finance, commodity, happy, energy);
  pointing the embed at the finance variant is a configuration choice, not a
  fork.
- **Health:** the project's own `/api/health` (seed freshness, budgeted at 30
  minutes) is the health surface; the monitoring tab shows the fallback when
  it is stale.

## The boundary (watching, not trading)

The world monitor holds no order path, subscribes to no platform data, and no
platform code links it — the platform subscribes only for display data. The
machine news pipeline (GDELT, curated RSS, the calendar, FRED, FinBERT) is the
only news path that strategies, bots, and copy groups may consume, and it
stays entirely separate from the world monitor's own GDELT consumption. The
AGPL obligation is discharged by the isolation itself: own process, served
unmodified, source is this tree plus the upstream repository.

## Upgrade path

Mirror re-sync and re-pin, never a patch. If a feature is missing, the
escalation is the §47.2 sequence (clone → analyze → extract → record the
divergence in the notices), never a local edit of this tree.
