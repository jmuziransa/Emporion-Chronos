# Emporion Chronos

**One platform for your entire trading operation.**

Emporion Chronos is a self-hostable trading platform — recovered from the original
`trading-bot` project (lost to a disk wipe, rebuilt from the opencode session database)
and expanded far beyond a copier: account groups that follow a leader, rule-driven
strategies, smart order routing (TWAP / trailing / TP ladders), market intelligence and
24/7 monitoring, with MetaTrader 5 integration through
[mt5-httpapi](https://codeberg.org/psyb0t/mt5-httpapi).

```
Emporion-Chronos/
├── backend/     Python FastAPI — 4 engines (copying · execution · strategies · monitoring),
│                risk pipeline, SQLite DB, broker adapters, db/ schema + migrations
├── frontend/    Next.js 16 dashboard — landing page + /dashboard/* sections
├── monitoring/  worldmonitor (vendored as-is) — global intelligence dashboard + market data
└── docs/        Recovery notes + architecture
```

## The platform

| Section | Route | What it does |
|---|---|---|
| Landing | `/` | Explains the whole platform; CTA → dashboard |
| Overview | `/dashboard` | Portfolio equity, P/L, equity curve, copier status, event feed |
| Accounts | `/dashboard/accounts` | Connect MT5 / TradeLocker / Match-Trader / paper accounts |
| Copier | `/dashboard/copier` | TradersConnect-parity copiers (incl. auto-synced group copiers) |
| Groups | `/dashboard/groups` | Follow-the-leader account groups |
| Strategies | `/dashboard/strategies` | Rule-driven strategies hooked to a main account |
| Trade | `/dashboard/trade` | Manual terminal + smart execution (TWAP, trailing, ladders, partial close) |
| Analyzer | `/dashboard/analyzer` | ROI, win rate, drawdown, profit factor per account + portfolio |
| Market | `/dashboard/market` | Live quotes (worldmonitor-backed), sentiments, calendar, news |
| Monitoring | `/dashboard/monitoring` | Engine health, account latency, alerts + worldmonitor embed |
| Admin | `/dashboard/admin` | Users, kill switch, ops |

### Follow the leader (the core flow)

```
strategies ──signal──▶ execution ──fills──▶ LEADER account
                          │ TWAP · trailing · TP ladder
                          ▼
copying (group copier, master = leader) ──▶ every member account
                          │ open · modify · partial-close · close
                          ▼
monitoring ──alerts──▶ dashboard + REST API
```

- A **group** bundles accounts and picks a **leader**. Setting a leader auto-creates the
  group's copier (`copiers.group_id`), so any position opened on the leader — manually,
  by a strategy hooked to it, or by a TWAP schedule — is executed on every member.
- **Partial closes propagate**: the leader closes half, every follower closes its
  proportional half. SL/TP changes propagate too.
- Every engine and capability is reachable via REST (`/api/...`) — any service can drive
  the same flow.

### Engines (`backend/app/engines/` — one folder per engine)

| Engine | Folder | Responsibility |
|---|---|---|
| Copying | `engines/copying/` | Master→follower replication, sizing, equity guards, partial-close propagation |
| Execution | `engines/execution/` | Smart order routing: TWAP slicing, trailing stops, TP ladders |
| Strategies | `engines/strategies/` | Rule evaluation (MA cross, RSI, breakout, schedules) → signals on the hooked account |
| Monitoring | `engines/monitoring/` | Account health/latency, copier errors, engine liveness, alerts |
| Risk | `engines/risk/` | 5-layer order pipeline: kill switch → blackout → caps → daily loss → equity floor |
| Core | `engines/core/` | Shared models (ExecutionIntent, Signal) + planner primitives |

### Copier features (TradersConnect parity)

5 risk types (Fixed Lot · Lot Multiplier · Balance Multiplier · Fixed Balance Multiplier ·
Fixed % Risk), auto + manual symbol mapping, symbol filters, UTC trading hours,
copy SL/TP, reverse mode, strict close, copy expiry, copy existing trades, per-copier
equity protection, live copier logs, global kill switch.

### Smart order routing

- **TWAP** — slice large orders across a time window (each slice idempotent)
- **Trailing stop** — activates after N pips, trails at a distance, moves in steps
- **Take-profit ladder** — staged partial closes at ascending profit rungs
- **Partial close** — anywhere, any time; leader partials fan out to followers

## Quick start

### 1. Backend (Python 3.11+)

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
./run.sh                                         # http://localhost:8000 (docs at /docs)
```

Fresh databases seed a demo environment (`demo@emporion.local` / `demo1234`):
a leader account, followers, a follow-the-leader group and a starter strategy.

### 2. Frontend (Node 20+)

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000 → landing page → /dashboard
```

### 3. World Monitor (optional but recommended)

```bash
# docker (port 3080, requires 4 generated secrets — see monitoring/README.md)
docker compose --profile monitor up -d --build
# or native dev (zero keys needed)
cd monitoring/worldmonitor && npm install && npm run dev
```

Then set `EMPORION_MONITOR_API_URL` (backend) and `NEXT_PUBLIC_MONITOR_EMBED_URL`
(frontend) to point at it. Without it, the Market section falls back to keyless
public sources automatically.

### Docker (all core services)

```bash
docker compose up --build            # backend :8000 + frontend :3000
```

## Database

The database code lives in [`backend/db/`](backend/db/) (committed to git):
`schema.sql` (canonical schema), `migrations/` (forward migrations applied
automatically), and a README. The runtime `emporion.db` binary stays out of
git; recreate it any time from the schema.

## API

FastAPI + OpenAPI docs at `http://localhost:8000/docs`. Highlights:

```
POST /api/trading/intents        smart-routed order (TWAP / trailing / ladder)
POST /api/smart-orders/twap      TWAP schedule
POST /api/smart-orders           attach trailing stop / TP ladder to a position
GET  /api/groups · POST /api/groups/{id}/leader      follow-the-leader groups
GET  /api/strategies · POST /api/strategies/{id}/start
GET  /api/monitoring/overview · /api/monitoring/alerts
GET  /api/market/quotes          worldmonitor-backed quotes + fear & greed
WS   /events/ws                  live event stream (per-user rooms)
```

## Broker adapters

Paper (built-in deterministic simulator) · MetaTrader 5 (mt5-httpapi bridge) ·
TradeLocker · Match-Trader. Credentials are Fernet-encrypted at rest and never
returned by the API.

## License

See [LICENSE](LICENSE).
