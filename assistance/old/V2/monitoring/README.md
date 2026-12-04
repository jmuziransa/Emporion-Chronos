# Monitoring — worldmonitor (vendored, as-is)

This folder contains the **entire worldmonitor repository** placed on our
server exactly as it is (upstream mirror: koala73/worldmonitor v2.11.9,
AGPL-3.0). It powers two things in Emporion Chronos:

1. **The dashboard Monitoring section** — the full global-intelligence
   dashboard (news, conflicts, markets, globe) embedded at
   `/dashboard/monitoring` (iframe) and available full-page on its own port.
2. **The Market section data** — the backend proxies worldmonitor's keyless
   market endpoints (`/api/market/v1/list-market-quotes`,
   `list-commodity-quotes`, `list-crypto-quotes`, `get-fear-greed-index`)
   when `EMPORION_MONITOR_API_URL` is set; otherwise it falls back to the
   same public sources worldmonitor itself uses (Yahoo Finance, CoinGecko,
   alternative.me).

## Running it

The stack is self-contained (app + Redis + redis-rest + AIS relay).

**Docker (recommended):**

```bash
cd monitoring/worldmonitor
cp .env.example .env
# generate the required secrets:
#   REDIS_PASSWORD=$(openssl rand -hex 32)
#   REDIS_TOKEN=$(openssl rand -hex 32)
#   WM_SESSION_SECRET=$(openssl rand -hex 32)
#   RELAY_SHARED_SECRET=$(openssl rand -hex 32)
docker compose up -d          # http://localhost:3000
```

Or from the repo root with the `monitor` profile (maps to host port **3080**):

```bash
docker compose --profile monitor up -d --build
```

**Native dev (zero env vars needed — keyless sources work out of the box):**

```bash
cd monitoring/worldmonitor
npm install
npm run dev                    # http://localhost:3000 (Node 24, see .nvmrc)
```

Then point Emporion Chronos at it:

```bash
# backend/.env
EMPORION_MONITOR_API_URL=http://localhost:3000
# frontend
NEXT_PUBLIC_MONITOR_EMBED_URL=http://localhost:3080
```

## Embedding notes

- The `/embed` route is the official iframe surface
  (`/embed?panel=map&theme=dark&variant=finance`).
- The main dashboard sends `frame-ancestors 'self' *.worldmonitor.app`; to
  iframe it directly, patch `docker/nginx.conf` in your deployment to add
  your Emporion Chronos origin (or link out with the "Full page" button,
  which always works).
- Optional data keys (`FINNHUB_API_KEY`, `FRED_API_KEY`, `ACLED_*`, …) unlock
  extra panels — everything degrades gracefully without them. See
  `worldmonitor/SELF_HOSTING.md` for the full reference.
