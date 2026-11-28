# WorldMonitor — Analysis Report for Emporion-Chronos Vendoring

Analyzed repo: `https://github.com/jmuziransa/worldmonitor` (main branch, shallow clone).
Analyzed commit: `502a3b86be6ca5353d30b5340de7fb8750d0ca74` (2026-11-28), package version **2.11.9**.
Note: this repo is a mirror/fork of **`koala73/worldmonitor`** (the official project, `worldmonitor.app`). Upstream badges/links point at `koala73/worldmonitor`. Size: ~241 MB working tree, 10,850 tracked files.

---

## 1. Overview & Stack

**World Monitor** is a real-time global intelligence dashboard: AI-aggregated news, geopolitical monitoring (conflicts, military flights, ships, earthquakes, outages), and a **finance/market radar** (stock indices, commodities, FX, crypto), rendered on a 3D globe (globe.gl/Three.js) + WebGL map (deck.gl/MapLibre).

| Layer | Technology |
|---|---|
| Frontend | Vanilla TypeScript (no React/Vue), **Vite 6** multi-page build, PWA (vite-plugin-pwa), i18next (50+ locales) |
| API | Two interchangeable backends: **Vercel Edge Functions** (`api/**` + `server/**`, generated from protobuf via `sebuf`) and a **Node "local API" sidecar** used in Docker/Tauri (`src-tauri/sidecar/local-api-server.mjs`) |
| Data | **Redis via Upstash REST protocol** (seed cache + rate limits). No SQL DB in the core stack |
| Seeders/relay | Node scripts (`scripts/seed-*.mjs`) + a **Railway/Docker relay** (`scripts/ais-relay.cjs`, ~13.5k lines) that continuously seeds Yahoo/CoinGecko/etc. quotes into Redis |
| Convex | `convex/` — **only for hosted cloud features** (accounts, payments, notifications, entitlements). Self-hosted works without Convex |
| Desktop | Tauri 2 (Rust) wrapper |
| Node | **Node.js 24** (`.nvmrc` = `24`; minimum 22.19) |

Build surfaces: 6 site variants from one codebase (`full`/world, `tech`, `finance`, `commodity`, `happy`, `energy`) selected by `VITE_VARIANT`. License: **AGPL-3.0-only** (see Gotchas).

## 2. How to Run

### Dev (hot reload — full API included)
```bash
nvm install            # reads .nvmrc → Node 24
npm install            # postinstall runs inventory:facts (needs node only)
npm run dev            # → http://localhost:3000   (override port: DEV_PORT=8080 in .env.local)
npm run dev:finance    # finance variant, etc. (dev:tech|happy|commodity|energy)
```
The Vite dev server **mounts the entire API** (`/api/**`) in-process via a middleware that imports `server/router.ts` and all domain gateways (vite.config.ts ~line 600). Dev proxy rules also pass through third-party feeds (`/rss/bbc`, `/api/earthquake`→USGS, `/api/fred-data`→FRED, `/api/pizzint`, `/widget-agent`→Railway SSE relay, etc.).

**Dev works with zero env vars.** Without `UPSTASH_REDIS_REST_URL/TOKEN` all Redis reads return "miss" and seeded panels (markets, FRED, etc.) come back empty/degraded; direct public sources (USGS earthquakes, RSS proxies) still work. Point dev at the Docker Redis by exporting `UPSTASH_REDIS_REST_URL=http://localhost:8079` + `REDIS_TOKEN` to get seeded data.

### Production build (static SPA + edge/sidecar API)
```bash
npm run build          # variant "full": security check → blog → /pro → corpus → sitemap → tsc → vite build
npm run build:finance  # (also :tech :commodity :happy :energy)
npm run build:full     # everything incl. MCP plugin views (vite.plugin.config.ts) + source-map check
npm run preview        # vite preview of dist/
```
`build` runs heavy pre-steps (`docs:dates --fetch-history` needs git history; `build:blog` and `build:pro` run `npm ci` in sub-workspaces → network needed). For a lean vendor, `npx tsc && npx vite build` (with `VITE_VARIANT=full`) reproduces the core SPA. Build output renames `index.html` → **`dashboard.html`** (nginx and Vercel both map `/`/`/dashboard` to it).

### Self-host (recommended path — Docker)
```bash
# 4 required secrets (compose refuses to start without them):
echo "RELAY_SHARED_SECRET=$(openssl rand -hex 32)" >> .env
echo "REDIS_PASSWORD=$(openssl rand -hex 32)"      >> .env
echo "REDIS_TOKEN=$(openssl rand -hex 32)"         >> .env
echo "WM_SESSION_SECRET=$(openssl rand -hex 32)"   >> .env   # ≥32 chars or container exits

docker compose pull && docker compose up -d   # images: ghcr.io/koala73/worldmonitor-selfhosted[:tag]
./scripts/run-seeders.sh                      # one-off seed of ~100 datasets into Redis
# or the one-liner: curl -fsSL https://www.worldmonitor.app/install.sh | bash
```
Containers & ports:

| Container | Role | Port |
|---|---|---|
| `worldmonitor` | nginx (static dist) + Node API sidecar (supervisord) | host **3000** (`WM_PORT`) → container 8080 |
| `redis` | data store (256 MB LRU) | internal 6379 |
| `redis-rest` | Upstash-compatible REST proxy | host `127.0.0.1:8079` |
| `ais-relay` | live AIS/X/Telegram feeds **+ market/commodity/crypto quote seeding from Yahoo/CoinGecko** (default every 15 min, `MARKET_YAHOO_REFRESH_INTERVAL_MS`) | internal 3004 |

Dev port: **3000**. Vite `preview` uses 4173 (default). Docker host port default 3000.

## 3. Environment Variables

`.env.example` documents **286 keys** — almost all optional. Groups:

- **Required (Docker self-host, generate yourself):** `RELAY_SHARED_SECRET`, `REDIS_PASSWORD`, `REDIS_TOKEN`, `WM_SESSION_SECRET`
- **Self-host operator keys:** `WORLDMONITOR_VALID_KEYS` (comma list of `wm_…` keys accepted as `X-WorldMonitor-Key` on MCP/REST), `WORLDMONITOR_RELAY_KEY`, `WORLDMONITOR_SELFHOST_RELAY`, `WM_PORT`, `WM_TRUSTED_PROXY_CIDRS`, `WORLDMONITOR_PUBLIC_HTTPS`
- **LLM/AI:** `OPENROUTER_API_KEY`, `LLM_API_URL`/`LLM_API_KEY`/`LLM_MODEL` (any OpenAI-compatible endpoint), `OLLAMA_API_URL`/`OLLAMA_MODEL`, `ANTHROPIC_API_KEY`, `FORECAST_LLM_*`
- **Markets/economics:** `FINNHUB_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `FRED_API_KEY`, `EIA_API_KEY`, `COINGECKO_API_KEY`/`COINGECKO_DEMO_API_KEY`, `POLYMARKET_ENABLED`
- **Conflict/OSINT:** `ACLED_EMAIL`/`ACLED_PASSWORD`/`ACLED_ACCESS_TOKEN`, `UCDP_ACCESS_TOKEN`, `CLOUDFLARE_API_TOKEN`, `NASA_FIRMS_API_KEY`, `X_BEARER_TOKEN`, `REDDIT_*`, `TELEGRAM_*`
- **Aviation/maritime/energy:** `AVIATIONSTACK_API`, `OPENSKY_CLIENT_ID/SECRET`, `TRAVELPAYOUTS_API_TOKEN`, `AISSTREAM_API_KEY`, `GIE_API_KEY`, `ENTSO_E_TOKEN`, `WINGBITS_API_KEY`
- **Cloud-only (ignore when vendoring):** `CONVEX_URL`/`CONVEX_DEPLOY_KEY`, `CLERK_*`, `DODO_*` (payments), `RESEND_*`, `VAPID_*`, `SENTRY` (`VITE_SENTRY_DSN`)
- **Frontend build flags:** `VITE_VARIANT`, `VITE_WS_RELAY_URL`, `VITE_PMTILES_URL`, `VITE_ENABLE_AIS`, `VITE_CONVEX_URL`, `DEV_PORT`, …

## 4. Runs "As Is" Without Keys? — Yes

- `npm run dev` runs with **no environment variables** (README, confirmed in code: Redis reads degrade to misses).
- Docker self-host: the **dashboard works out of the box with public/keyless sources** (earthquakes USGS, RSS, conflicts…). Keys only unlock extra feeds; features "degrade gracefully".
- Market data is **keyless**: the relay seeds quotes from `query1.finance.yahoo.com/v8/finance/chart/<symbol>` (no key) and CoinGecko keyless tier. `FINNHUB_API_KEY` is only used for *gap fetches* of custom watchlist tickers.
- Deterministic demo fixtures ship in **`public/sandbox/*.json`** (e.g. `list-market-quotes.json`, `get-forecasts.json`) — schema-valid sample responses, no auth. `demos/verification-desk` is a demo surface too. There is no global "offline demo mode" toggle; empty data simply renders empty panels with last-good caching in the browser (circuit breakers + localStorage persistence).

## 5. Entry HTML Pages

| File | Built by | What it shows |
|---|---|---|
| `index.html` (→ `dashboard.html`) | `vite build` | **Main dashboard**: globe/flat map, news panels, market radar, conflicts, military flights, CII country instability, ~200 panels (`src/components/*Panel.ts`) |
| `embed.html` (`/embed`) | `vite build` | **Iframe embed surface** (map / chokepoint strip / fear&greed panels) — CSP `frame-ancestors *` |
| `settings.html` | `vite build` | Settings UI (sources, themes, watchlist, API keys, embeds) |
| `live-channels.html` | `vite build` | Live TV/news channel management (hls.js) |
| `mcp-grant.html` | `vite build` | MCP OAuth authorization consent page |
| `verify.html` | `vite build` | Claim-checking surface |
| `desktop-sign-in.html` | `vite build` | Desktop app sign-in callback |
| `plugin.html` | `vite.plugin.config.ts` | MCP App view: "News and Maps" (for ChatGPT/Claude hosts) |
| `country.html` | `vite.plugin.config.ts` | MCP App view: country brief |
| `market.html` | `vite.plugin.config.ts` | **MCP App view: "Market Radar"** — equities/commodities/crypto/gulf/sectors quotes with sparklines, driven by JSON-RPC postMessage from the MCP host |
| `public/offline.html`, `404.html`, `500.html` | static | PWA fallbacks |

Dashboard contents (panels worth reusing): `MarketPanel`, `FearGreedPanel`, `ETFFlowsPanel`, `EarningsCalendarPanel`, `MarketBreadthPanel`, `GoldIntelligencePanel`, `CotPositioningPanel`, `YieldCurvePanel`, `OilInventoriesPanel`, `EnergyComplexPanel`, `FxPanel`, `StablecoinPanel`, `PredictionPanel` (Polymarket), `MacroTilesPanel`, `NewsPanel`, `CIIPanel`, etc.

## 6. Market Data — Concrete Endpoints for Emporion-Chronos "Market" Section

### A. Its own REST API (best proxy targets)
Base path on any deployment (self-hosted or `https://api.worldmonitor.app`). All GET. The **market quote endpoints are anonymous-accessible and rate-limited to 60 req/min/IP** (only AI endpoints are Pro-gated). Add `X-WorldMonitor-Key` (`wm_…`) for higher tiers; self-hosted accepts any key you put in `WORLDMONITOR_VALID_KEYS`.

**Market service** (`api/market/v1/[rpc].ts` → generated routes):
- `GET /api/market/v1/list-market-quotes?symbols=AAPL,MSFT,SPY` — equities/indices/ETFs. Default seeded universe (59 symbols incl. **^GSPC (S&P 500), ^DJI, ^IXIC**, mega-caps, Hang Seng, Nifty, plus aux: QQQ, ^VIX, NQ=F, ^TNX…). Shape: `{ quotes: [{symbol, name, display, price, change, sparkline[]}], asOf, finnhubSkipped, rateLimited, unavailableSymbols[] }`
- `GET /api/market/v1/list-commodity-quotes` — **gold (GC=F), silver, copper, WTI (CL=F), Brent (BZ=F), natgas, wheat, coffee, cocoa + FX pairs (EURUSD=X, USDJPY=X … 33 symbols)**, from `shared/commodities.json`. Shape: `{ quotes: [...] }`
- `GET /api/market/v1/list-crypto-quotes` — BTC, ETH, BNB, SOL, XRP, ADA, DOGE, TRX, AVAX, LINK (+ arbitrary CoinGecko ids, max 25). Shape: `{ quotes: [{name, symbol, price, change, sparkline[]}], unresolvedIds[], provider }`
- `GET /api/market/v1/get-fear-greed-index` — composite Fear&Greed (also anonymous `?public=1` + CDN-cacheable)
- `GET /api/market/v1/get-sector-summary` — sector rotation; `get-country-stock-index` — per-country indices; `get-price-history` — OHLC history for charts; `list-etf-flows`, `list-earnings-calendar`, `get-market-breadth-history`, `get-cot-positioning`, `get-insider-transactions` (Pro), `get-gold-intelligence` (Pro: COT, ETF holdings, CB reserves), `list-stablecoin-markets`, `list-gulf-quotes`, `list-crypto-sectors`, `list-defi-tokens`, `list-ai-tokens`, `analyze-stock`/`backtest-stock` (Pro, LLM)

**Economic service** (`api/economic/v1/[rpc].ts`): `get-fred-series?series_id=…` (allowlist: **DCOILWTICO (WTI), VIXCLS, DGS1..DGS30, T10Y2Y, CPIAUCSL, UNRATE, GDP, FEDFUNDS, M2SL, SOFR, GSCPI…**), `get-energy-prices`, `get-us-treasury-par-yield-curve`, `get-ecb-fx-rates`, `get-bis-exchange-rates`, `get-national-debt`, `get-oil-inventories`, `get-fao-food-price-index`, `get-economic-calendar`, `get-us-cpi-monthly` …

**Also relevant:** `GET /api/prediction/v1/list-prediction-markets` (Polymarket; public), `GET /api/news/v1/list-feed-digest` (public, 27 languages), `GET /api/bootstrap` (one-shot dashboard hydration bundle), `GET /api/health` (seed freshness), `GET /api/version`. Batch: `/api/batch/v1/…`. MCP: `POST /api/mcp` (`tools/list` public; `tools/call` needs key; tool `get_market_data`, UI `ui://worldmonitor/market-radar-v2.html`).

### B. Third-party upstreams it proxies (if we'd rather fetch directly)
- **Yahoo Finance chart API** (keyless): `https://query1.finance.yahoo.com/v8/finance/chart/<SYMBOL>?range=1mo&interval=1d` — used by relay/seeders for all stock/commodity/FX quotes (`scripts/ais-relay.cjs:3791`, `seed-market-quotes.mjs:191`, `seed-commodity-quotes.mjs:24`)
- **CoinGecko** `https://api.coingecko.com/api/v3` (keyless/demo/pro tiers) → fallback **CoinPaprika** (`api.coinpaprika.com`), relay fallback
- **FRED** `https://api.stlouisfed.org/fred/series/observations` (free key), **EIA**, **Alpha Vantage**, **Finnhub** (search + gap quotes), **Polymarket** (`api/polymarket.js`)

### C. Sandbox fixtures (zero-auth demo data)
`https://www.worldmonitor.app/sandbox/list-market-quotes.json` (and local `public/sandbox/…`) — deterministic sample of every response shape above; `public/sandbox/index.json` lists all operations.

## 7. Embedding Options

1. **`/embed` iframe (official, iframe-safe):** `<iframe src="https://YOUR-HOST/embed?panel=map&theme=dark&layers=conflicts,earthquakes,stockExchanges&center=20,0&zoom=1&variant=full">`. Panels: `map`, `chokepoint-strip`, `fear-greed`. Map has **14 layers** (conflicts, earthquakes, protests, weather, cables, pipelines, chokepoints, tradeRoutes, economic, stockExchanges, financialCenters, centralBanks, commodityHubs, gulfInvestments). `map` is *tiered*: keyless free tier (3 default layers, hourly refresh) or scoped **embed key** (`wme_…` via `POST /api/embed/session`, 10-min refresh, all layers). `/embed` and `/embed.js` send `frame-ancestors *` / `Access-Control-Allow-Origin: *`. Loader snippet: `<script src="https://YOUR-HOST/embed.js" data-panel="map" data-theme="dark" data-height="420" data-key="wme_…">`.
2. **Full dashboard iframe:** works in dev (localhost allowed) but the self-hosted nginx CSP pins `frame-ancestors 'self' https://*.worldmonitor.app` — to embed `dashboard.html` inside Emporion-Chronos you must edit `docker/nginx.conf` (or `vercel.json` headers) since you control the deployment. Alternatively link out to a subpath mount.
3. **MCP plugin views** (`market.html`, `country.html`, `plugin.html`): standalone quote/brief pages driven by JSON-RPC `postMessage` — could be hosted and iframed by Emporion-Chronos with a small host shim (they wait for the parent to push `stocks-bootstrap`, `commodities-bootstrap`, `crypto` datasets — exactly what our Market section needs).
4. **Data-only integration:** just call the REST endpoints in section 6.A from the Emporion-Chronos server (no iframe at all) — CORS is restricted to `*.worldmonitor.app` (+localhost in dev), so **proxy server-side or same-origin**, or edit `server/cors.ts`/`api/_cors.js` in the vendored copy.

## 8. Gotchas

- **License: AGPL-3.0-only.** Vendoring into Emporion-Chronos (even internal SaaS) requires complying with AGPL (source availability for the combined work served over network). Trademark: don't present a fork as official worldmonitor.app.
- **Node 24 required** (`.nvmrc`); Node ≤18/20 breaks `npm install` (`file:vendor/braces` comparator error). Node 22.19 is the floor.
- **Repo weight:** 241 MB / 10.8k files + heavy `npm install` (onnxruntime-web, deck.gl, maplibre, d3, transformers.js; `vendor/` file: deps). Bundle budgets are enforced (`npm run bundle:check`). Expect a large `dist/` (hundreds of MB with PWA precache, pmtiles fonts, textures).
- **`npm run build` is not hermetic**: fetches git history (`docs:dates`), builds `blog-site/` and `pro-test/` sub-workspaces (`npm ci` inside), builds sitemaps/corpus. Offline/lean builds: `VITE_VARIANT=full npx tsc && npx vite build`.
- **CORS hard-coded** to `*.worldmonitor.app` (+ `localhost` when `NODE_ENV != production`, + tauri schemes). `CORS_ORIGIN` env only applies to the separate consumer-prices service. Same-origin reverse proxying from Emporion-Chronos is the clean path.
- **Redis is the contract**: all market/economic endpoints read seed keys (`market:stocks-bootstrap:v1`, `market:commodities-bootstrap:v1`, `market:crypto:v1`, `market:fear-greed:v1`, `fred:<series>:0`…). Without the relay or seeders running, endpoints return empty/`seedUnavailable` — not errors. Seed freshness budget: ~30 min (`api/health`).
- Rate limits: 60/min per IP on the quote endpoints (fail-closed policy); plan caching in Emporion-Chronos (mirror their 5-min TTL).
- Self-host secrets are **mandatory** (4 keys); `WM_SESSION_SECRET` must be ≥32 chars or the container exits.
- Redis capped at 256 MB LRU — panels can lose seed data between runs if you enable many seeders.
- The API needs no Convex/DB in self-host mode; Convex/Clerk/Dodo only power hosted accounts/payments — safe to ignore when vendoring.
- Yahoo endpoints are unauthenticated — expect occasional 429s (the relay already implements last-good merging + gates).

## 9. Recommended Approach for Emporion-Chronos

1. **Vendor as-is** under `apps/worldmonitor/` (it's self-contained; keep `.nvmrc`, run with Node 24). Serve via the official Docker image or compose stack behind your reverse proxy at e.g. `/worldmonitor/` (note: SPA expects root paths — a subdomain like `monitor.emporion.example` is easier than a subpath).
2. **Market section data**: proxy server-side from your Emporion-Chronos backend to its own worldmonitor instance:
   - `list-market-quotes` (S&P 500 = `^GSPC`, mega-caps), `list-commodity-quotes` (gold `GC=F`, WTI `CL=F`, FX), `list-crypto-quotes` (BTC…), `get-fear-greed-index`, `get-sector-summary`, `economic/v1/get-fred-series?series_id=DCOILWTICO|VIXCLS|DGS10`.
   - Cache 5 min server-side (matches their seed cadence) to stay under the 60/min limit.
3. **Embedding**: use `/embed?panel=map&layers=stockExchanges,commodityHubs,economic&…` iframes for visuals; use `market.html`'s renderer (postMessage JSON-RPC) as a reference implementation for our own Market UI; or skip iframes and build our UI on the JSON endpoints.
