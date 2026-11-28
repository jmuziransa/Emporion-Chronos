# Emporion Chronos

**One trade. Every account. Any platform.**

Emporion Chronos is a self-hostable, cross-platform **trade copier** — recovered from the
original `trading-bot` project (lost to a disk wipe, rebuilt from the opencode session
database) and improved with multi-user auth, TradersConnect-parity copier features, and
MetaTrader 5 integration through [mt5-httpapi](https://codeberg.org/psyb0t/mt5-httpapi).

```
Emporion-Chronos/
├── backend/    Python FastAPI — API, copy engine, risk pipeline, SQLite DB, broker adapters
├── frontend/   Next.js 16 dashboard — trading UI, copier management, analyzer, admin
└── docs/       Recovery notes + architecture
```

## Features

### Copier (TradersConnect parity)
| Feature | Where |
|---|---|
| Master → follower real-time mirroring | `backend/app/engine/service.py` |
| 5 risk types: Fixed Lot · Lot Multiplier · Balance Multiplier · Fixed Balance Multiplier · Fixed % Risk | `backend/app/engine/sizing.py` |
| Equity Protection (24/7 floor + max daily loss, auto close-all & pause) | `engine/service.py::_run_equity_guards` |
| Auto symbol mapping + manual map (EURUSD.a → EURUSD) | `engine/planner.py::map_symbol` |
| Trade filters (include/exclude symbols, UTC trading hours) | `engine/planner.py` |
| Copy SL/TP, pending orders, strict close, copy expiry | copier config |
| Reverse mode (copy buy as sell) | copier config |
| Copy existing trades (one-shot "catch up") | `POST /copiers/{id}/copy-existing` |
| Copier logs — every copy/skip/failure with reasons | `copier_logs` table + UI |
| 5-layer risk pipeline: kill switch → blackout → caps → daily loss → equity floor | `backend/app/engine/risk.py` |
| Analyzer: ROI, win rate, drawdown, profit factor per account + portfolio | `backend/app/services/analytics.py` |
| Market tools: sentiments (live positions), calendar, news (seed data) | `backend/app/services/market.py` |
| Global kill switch (admin) | `POST /admin/kill-switch` |

### Platform
- **Multi-user from day one**: JWT auth + refresh rotation, RBAC (`user` / `lead_trader` / `admin`), row-level isolation (foreign accounts are 404, not 403), API-key tier for ops.
- **Encrypted broker credentials**: Fernet at rest, never returned by the API (masked login only).
- **Idempotent orders**: `client_order_id` makes every order safe to retry — same semantics as mt5-httpapi.
- **Live events**: WebSocket (`/events/ws`) + polling feed (`/events/recent`), per-user rooms.
- **Broker adapters**: Paper (built-in deterministic simulator) · MetaTrader 5 (mt5-httpapi) · TradeLocker · Match-Trader.
- **DB**: SQLite (WAL) with a thin DAL — Postgres-swappable later.

## Quick start

### 1. Backend (Python 3.11+)

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- API docs: http://localhost:8000/docs (OpenAPI)
- On first start with `EMPORION_SEED_DEMO=1` (default) a demo environment is seeded:
  - user `demo@emporion.local` / `demo1234` (admin)
  - 3 paper accounts (Master $10k, Follower A $5k, Follower B $20k)
  - an active 1:1 copier with equity protection + trade history

### 2. Frontend (Node 20+ / bun)

```bash
cd frontend
bun install        # or: npm install
cp .env.example .env
bun run dev        # or: npm run dev  → http://localhost:3000
```

Open http://localhost:3000 → **Explore the live demo** → the dashboard is fully wired
to the backend (orders, copying, analytics, events — all real API data).

### 3. Tests

```bash
cd backend
python -m pytest tests/ -q        # 97 tests: auth, isolation, copiers, sizing,
                                  # risk pipeline, engine cycles, MT5 adapter
                                  # (unit + live fake mt5-httpapi server), analytics, WS
```

## MetaTrader 5 via mt5-httpapi

Emporion Chronos talks to MetaTrader 5 through
[mt5-httpapi](https://codeberg.org/psyb0t/mt5-httpapi) (also mirrored on GitHub:
`psyb0t/mt5-httpapi`) — real MT5 in a Windows VM behind nginx, exposed as REST:

```
http://<host>:8888/<broker>/<account>/...
```

**Setup**
1. Stand up mt5-httpapi per its README (Docker + KVM; ~20 GB disk, config.yaml with your
   broker login/server/password and an `api_token`).
2. In Emporion Chronos → **Accounts → Bind Account → MetaTrader 5**, enter:
   - Base URL (e.g. `http://your-vm:8888`)
   - Broker key + Account key exactly as in mt5-httpapi `config.yaml`
   - The API token
3. Sync the account; the copier engine treats MT5 like any other platform.

**Hardening applied in the adapter** (`backend/app/brokers/mt5.py`)
- Safe retries on 503/504 (MT5 busy / wedged calls)
- Retcode handling: 201/DONE fills, 10008 pending, everything else surfaces the broker comment
- `client_order_id` sanitized to the 1–31 char `[A-Za-z0-9._:-]` rule → duplicate sends can
  never double-fill
- Non-JSON error bodies (Flask/nginx HTML) wrapped cleanly instead of crashing parsers
- `DONE_PARTIAL` (10010) on close treated as success so callers re-read state instead of
  double-closing

## Architecture

```
                       ┌────────────────────────────┐
  Browser ──httpOnly──▶│  Next.js frontend (3000)   │
                       │  route handlers proxy      │
                       └────────────┬───────────────┘
                                    │ REST + WS (server-side, Bearer JWT)
                                    ▼
                       ┌────────────────────────────┐
                       │  FastAPI backend (8000)    │
                       │  auth · accounts · copiers │
                       │  orders · analytics · WS   │
                       ├────────────────────────────┤
                       │  CopyEngine (async loop)   │
                       │  planner → risk → executor │
                       │  reconciler · equity guard │
                       ├────────────────────────────┤
                       │  Broker adapters           │
                       │  paper · mt5 · tradelocker │
                       │  matchtrader               │
                       └────────────┬───────────────┘
                                    ▼
                            SQLite (WAL) + EventBus
```

- The **engine owns every broker connection** (one adapter per account — the original
  trading-bot invariant). The API is a thin translator; it never touches broker clients.
- The browser **never sees a JWT**: tokens live in httpOnly cookies set by Next.js route
  handlers; all FastAPI calls are proxied server-side.
- Loop protection: copier legs are tagged `EC-…` in the order comment and are never
  re-broadcast, so chained copiers cannot feedback-loop.

## Configuration

Backend: `backend/.env` (see `backend/.env.example`) — `EMPORION_` prefix:
`DB_PATH`, `SEED_DEMO`, `JWT_SECRET`, `ENCRYPTION_KEY`, `ENGINE_INTERVAL_SEC`,
`MT5_BASE_URL`, …

Frontend: `frontend/.env` — `BACKEND_URL` (default `http://localhost:8000`).

## Repository layout

```
backend/
  app/
    api/          FastAPI routers (auth, accounts, copiers, trading, analytics, market, events, admin)
    brokers/      Adapter ABC + paper / mt5 (mt5-httpapi) / tradelocker / matchtrader clients
    engine/       CopyEngine, planner, sizing (5 risk types), risk pipeline
    services/     accounts, copiers, trading, analytics, market
    database.py   SQLite WAL schema + DAL
    security.py   PBKDF2, JWT, Fernet vault, API keys, WS tickets
    events.py     EventBus + per-user WebSocket rooms
    seed.py       demo environment bootstrap
  tests/          97 pytest tests incl. live fake mt5-httpapi server integration
frontend/
  src/app/                    single-page app (landing → auth → dashboard)
  src/app/api/                httpOnly-cookie auth handlers + generic proxy
  src/components/emporion/    views: Overview, Accounts, Copiers, Trade, Analyzer, Market, Admin
  src/lib/                    typed API client, store, types
docs/
  RECOVERY-NOTES.md           how this repo was recovered from opencode.db
```

## Roadmap

- [ ] Postgres storage option (DAL is thin by design)
- [ ] OpenAPI-generated TypeScript client (contract is frozen in `/openapi.json`)
- [ ] Telegram/email alert routing for equity-guard + kill-switch events
- [ ] cTrader / DXtrade adapters (same BrokerAdapter interface)
- [ ] Pending-order lifecycle copying on paper + MT5 (engine currently mirrors market positions)

## Disclaimer

Trading involves substantial risk of loss. Paper accounts are simulated; MT5 / TradeLocker /
Match-Trader adapters trade **real money** when connected to live accounts. Test with demo
accounts first. This software is provided as-is, without warranty of any kind.
