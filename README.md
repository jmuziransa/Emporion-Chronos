# Emporion Chronos

**One platform. Every market. Every strategy.**

Emporion Chronos is a self-hostable universal trading platform: research,
execution, copy trading, bot hosting, an honest backtester, a manual
terminal, and a certified public record — on one rail, with one record of
truth, built to the Emporion Chronos Master Plan (Build Edition, December
14, 2026).

The front door is the **trade screen** (`/trade`) — chart, drawing tools,
the one-click ticket, the watchlist, the order entry, the bottom panels —
with **Insights** (the journal's closed trades distilled: net P&L,
expectancy, the P&L curve, the calendar, the habits), the Analysis suite,
the Strategy Lab, the Library, Community, Copiers, Replay and Competitions
one rail away. Live prices stream from the demo ring, the MT5 bridge, or
any venue WebSocket (`docs/feeds.md`).

```
┌──────────────────────────────────────────────────────────────────────────┐
│  Browser tier — the terminal (Next.js + Vela charts + Pine Web Worker)    │
├──────────────────────────────────────────────────────────────────────────┤
│  Node sidecar — Vela + PineTS behind interfaces (localhost only)          │
├──────────────────────────────────────────────────────────────────────────┤
│  Python core — FastAPI: engines, relay, vault, audit chain, feeds        │
├──────────────────────────────────────────────────────────────────────────┤
│  Data plane — Postgres (record) · Redis (hot) · DuckDB (analyst)          │
│                Parquet (immutable archive)                               │
├──────────────────────────────────────────────────────────────────────────┤
│  Venues & terminals — adapters (paper, Match-Trader, TradeLocker, MT5     │
│  bridge, crypto, US equities) · terminal machines                         │
└──────────────────────────────────────────────────────────────────────────┘
```

## The plan's load-bearing rules

These rules come from the Master Plan and this codebase enforces them:

1. **One rail for every surface.** Chart clicks, the ticket, Pine strategies,
   bots, copy legs, and MCP agents all form *intents* with a client order id
   and pass the same seven relay rails, in fixed order: allowlist → position
   cap → daily loss cutoff → duplicate protection → trading hours →
   orders-per-day ceiling → kill switch (Plan §48.2). Exits are always allowed.
2. **Postgres is the source of record.** Redis holds hot bars and ticks,
   Parquet is the immutable archive, DuckDB federates. Data moves one way —
   Redis → Postgres → Parquet — and nothing rewrites history (Plan §50.3).
3. **Paper everywhere.** Paper accounts are venues — the default venue for
   every deploy — with the same rails, journal, and quality gate as live
   (Plan §54.2). Every connected venue is read-only until the account's
   attestations say otherwise (Plan §44.2).
4. **The kill switch is two switches**: *stop new intents* and *flatten
   everything* — one tap each, effective at the relay within one heartbeat,
   both survive restarts (Plan §26.1, Appendix H D8).
5. **Truth labels.** Every number a surface shows carries a provenance label:
   `declared`, `inferred`, `computed`, `simulated`, or `emulated` — never
   silently upgraded (Plan §55.6).
6. **Honest backtests.** The fill model is deliberately conservative (next-bar
   open + slippage, pessimistic intrabar resolution), the cost model applies
   before any number exists, walk-forward and Monte Carlo validate, and every
   run envelope is reproducible byte-for-byte (Plan §52).
7. **Agent proposes, human disposes.** AI agents read through scoped grants
   and propose orders into a confirmation queue; they never trade without
   consent (Plan §59.2).

## The API is its own service

Nothing is hard-wired between the frontend and the backend. The API
(FastAPI) runs on its own port (`8000`; `docker compose` maps it, the
compose frontend binds to it via `NEXT_PUBLIC_API_URL`), and the terminal's
client honors the same variable — unset means same-origin through the edge
(Caddy, D43). Any other service connects the same way:

| To connect | Use |
| --- | --- |
| REST surface (venues, orders, copy, lab, community, notebooks, …) | `http://localhost:8000/api/…` |
| The machine-readable contract | OpenAPI at `http://localhost:8000/docs` (Swagger UI + downloadable spec) |
| Streams (account events, fills) | SSE at the `/stream` endpoints — `Accept: text/event-stream` with a bearer token |
| Live market data feeds | `FEEDS` + `FEED_WS_*` on the backend — see `docs/feeds.md` |
| Agent/LLM consumers | the MCP grants surface (§59) — same rails, explicit grants, default nothing |
| Webhooks (outbound, signed) | the signed webhook endpoints (§60) |
| Cross-origin browser clients | set `CORS_ORIGINS` (comma-separated) on the backend to the client's origins |
| Health probe | `GET /api/health` — status + the hot store ping |

Moving the backend, pointing a second frontend at it, or integrating an
external service is an environment decision (`NEXT_PUBLIC_API_URL`,
`CORS_ORIGINS`, `FEEDS`, ports), never a code change.

## Repository layout

| Path | What it is |
| --- | --- |
| `backend/` | The Python core: FastAPI app, engines (copy, execution, relay, analytics, insights, alerts, backtest, optimizer, bots, notebooks, webhooks, certificates), venue adapters, MT5 bridge controller, streaming feeds, data plane, security core |
| `sidecar/` | The Node sidecar: unmodified LuxAlgo cores (Vela, PineTS) behind interfaces — headless validation and backtests (AGPL glue, see `docs/decisions.md`) |
| `frontend/` | The terminal: Next.js app — the trade screen (first page), Insights, chart trading, ticket, DOM, panels, editor, dashboards |
| `monitoring/worldmonitor/` | WorldMonitor vendored **unmodified** at the pinned mirror commit (Plan §16.3, Appendix H D52) — the Monitoring surface; never patched, only re-synced |
| `assistance/` | Reference repositories pulled whole for study and code-picking (LuxAlgo portfolio, venue SDKs, borrowing-guide projects) |
| `docs/` | Architecture, roadmap, decisions register, runbooks, feeds wiring, and `security.md` (what is enforced, where) |
| `scripts/` | `calc_v5.py` and friends — every numeric claim in the plan, computed |
| `.github/workflows/` | CI: backend tests, golden snapshots, build manifest check |

## Quickstart

**Docker (one command, three secrets):**

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"     # → EMPORION_SECRET_KEY
cd backend && python -c "from app.core.vault import Vault; print(Vault.generate_key())"
cd ..                                                            # → EMPORION_VAULT_KEY
docker compose up --build
# frontend  → http://localhost:3000  (lands on /trade)
# backend   → http://localhost:8000  (docs at /docs)
# sidecar   → http://localhost:7777  (localhost-only)
# worldmonitor (monitor profile) → http://localhost:3080
```

Compose refuses to start without those two keys, and so does the app: a
deployment that forgot them is a deployment whose tokens a laptop can forge and
whose venue credentials have nowhere to be sealed (see `docs/security.md`).

**First run** — nothing is seeded by hand. On boot the core creates the venue
rows and the core instrument set (`core/bootstrap.py`), so the first thing you
see after signing up is a ticket that works:

| Step | Call | What exists after |
| --- | --- | --- |
| 1 | `POST /api/auth/signup` | the account, and — when `EMPORION_ALLOW_FIRST_USER_OPERATOR` is on — the operator flag |
| 2 | `GET /api/venues` | `paper` (default) plus a row per registered adapter |
| 3 | `GET /api/market/instruments` | EURUSD, GBPUSD, USDJPY, XAUUSD, US30, BTCUSD |
| 4 | `POST /api/accounts` → `PATCH …/attestations` | a paper account, read-only until attested |
| 5 | `POST /api/accounts/{id}/orders` | a fill, a position, a journal entry, an audit event |

`python -m app.core.bootstrap` runs the same seed explicitly (CI does exactly
this on an empty database every push: the `first-run` job).

**No Docker (backend only):**

```bash
cd backend
pip install -r requirements.txt
./run.sh            # uvicorn app.main:app --reload
```

**Tests and lint:**

```bash
cd backend
pip install -r requirements-dev.txt        # pytest, pytest-asyncio, ruff
ruff check app tests                       # undefined names, unused imports
python -m pytest -q                        # 378 tests, 3 skips (vendored core absent)
cd ../sidecar && node --test               # 10 tests
cd ../frontend && npm ci && npm run build  # 14 routes
```

To click through the terminal against a live core, run `npm run dev` in
`frontend` (it proxies `/api/*` to `EMPORION_API_URL`, `http://localhost:8000`
by default, so the browser sees one origin). Do not run `npm run build` while
`next dev` is serving the same `.next` directory — the build overwrites the
dev server's manifests and every page starts answering 500 until `.next` is
removed and the server restarted.

The three skipped tests are the sidecar's validate/backtest path: it needs the
vendored, unmodified PineTS core at `assistance/PineTS/dist/pinets.dev.cjs`
(D30), which CI builds and a bare checkout does not have. They skip with that
reason rather than failing as if the glue broke.

The core runs on SQLAlchemy 2.0 — Postgres in production (compose), SQLite in
the test harness — and the hot store runs on Redis in production, fakeredis in
tests. The venue adapters run against recorded fixtures in CI (Plan §45.6),
so no test ever talks to a real venue.

## Build status

All eight plan phases are shipped, verified, and committed phase by phase
(gates and per-phase detail in `docs/roadmap.md`):

- [x] Phase 0 — copier options (symbol/magic/comment filters, lot refiner,
      delay controls, copier log streaming) — Plan §8
- [x] Phase 0.5 — data plane + chart: quality gate, rollup to
      Redis/Postgres/Parquet, Node sidecar with the unmodified LuxAlgo cores,
      AGPL decision recorded, WorldMonitor vendored — Plan §§12–13, 21, 50
- [x] Phase 1 — the MLP: the order rail (seven rails in fixed order, audit
      chain), venues/accounts/orders API, paper venue, reconciliation cycle,
      copy engine v2 leader-diff, MT5 bridge, the terminal — §48/§45/§15
- [x] Phase 2 — depth: honest backtester (walk-forward, Monte Carlo, cost
      model, golden snapshots), optimizer with fragility radius, bot pool,
      Match-Trader and TradeLocker adapters, hardening (vault, live ceremony,
      kill switch UX) — Plan §§14, 25, 44–47, 52, 56
- [x] Phase 3 — growth: no-code builder, converters, MCP grants, webhooks,
      community + certificates + competitions, portfolio, PWA + offline shell
      — Plan §§29, 37, 39–40, 53, 58–60
- [x] The references pass — the trade screen as the first page (`/trade`),
      Insights, the settings areas, the streaming feeds layer, the rail —
      after the TradeLocker references; see `docs/feeds.md`
- [ ] Continuous — operate, verify, decide (§42)

## License

The Python core and frontend are proprietary to the Emporion Chronos project.
The Node sidecar's glue code is published under AGPL-3.0 (Plan §11 Option B —
see `sidecar/LICENSE`), because it serves the AGPL-licensed LuxAlgo cores
(PineTS, vela-pinets) over a process boundary. `monitoring/worldmonitor` is
upstream koala73/worldmonitor, AGPL-3.0, served unmodified. See
`THIRD-PARTY-NOTICES.md` for the complete dependency license inventory
(Plan §47.4).
