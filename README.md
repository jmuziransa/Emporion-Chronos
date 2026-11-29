# Emporion Chronos

**One platform. Every market. Every strategy.**

Emporion Chronos is a self-hostable **universal trading platform** — recovered from
the original `trading-bot` project and rebuilt into a full-stack research, execution
and copy-trading system: 14 engines, 9+ broker/exchange integrations, our own
MetaTrader 5 / MetaTrader 4 bridge, a strategy lab (no-code + Python + webhooks +
external runners), backtesting, quant research, AI agents, marketplace, risk
guardrails, automation triggers, notifications and billing (free during beta).

```
Emporion-Chronos/
├── backend/
│   ├── app/
│   │   ├── engines/     14 engines, each in its own subfolder:
│   │   │                copying · execution · strategies · monitoring · data
│   │   │                lab · backtest · quant · ai · marketplace · analytics
│   │   │                automation · notifications · billing
│   │   ├── bridges/     Chronos Bridge — our OWN MetaTrader 5/4 integration
│   │   │                (HTTP+JSON EA protocol, MQL4/MQL5 EAs, simulators)
│   │   ├── brokers/     paper, MetaTrader 5 (x2), TradeLocker, Match-Trader,
│   │   │                cTrader, DXtrade, IBKR, Alpaca, Tradier, crypto (ccxt)
│   │   ├── adapters/    40+ third-party repo integrations (registry + runners)
│   │   └── api/         24 routers — everything reachable via REST API
│   ├── db/              schema.sql + numbered migrations + migrate.py runner
│   └── tests/           438 tests, all green
├── frontend/            Next.js 16 — shadcn/ui + lucide-react + recharts;
│                        landing → /dashboard with 16 sections
├── monitoring/          worldmonitor (vendored as-is) — intelligence dashboard
└── docs/                architecture, roadmap, integration matrix
```

## Quickstart

**Docker (recommended — one command, no dev servers):**

```bash
docker compose up --build
# frontend  → http://localhost:3000
# backend   → http://localhost:8000  (docs at /docs)
# worldmonitor stack included
```

**No Docker:**

```bash
cd backend && pip install -r requirements.txt && ./run.sh
cd frontend && npm install && npm run build && npm start
```

Demo login (seeded on fresh DB): `demo@emporion.local` / `demo1234` (admin).

## The dashboard

| Section | Route | What it does |
|---|---|---|
| Overview | `/dashboard` | Total revenue + analysis of every subcategory, equity curve, alerts, engine status |
| Copier | `/dashboard/copier` | Full-featured copiers (groups, partial close, reverse copy, monitor-only mode, timed pause, per-symbol overrides, magic/comment filters, copy-delay window, templates) |
| Accounts | `/dashboard/accounts` | Connect broker accounts across 9+ platforms; scoped account sharing (view/manage, revocable) |
| Groups | `/dashboard/groups` | Follow-the-leader account groups |
| Trade | `/dashboard/trade` | Manual terminal + smart execution (TWAP, trailing, TP ladders, partial close) |
| Strategies | `/dashboard/strategies` | **Strategy Lab** — visual builder, Python sandbox, TradingView webhooks, external runners (C++/any language via SRP), EA/Pine importers |
| Backtests | `/dashboard/backtests` | Vectorized sweeps + event-driven simulation, Monte Carlo, walk-forward |
| Quant | `/dashboard/quant` | Factor analysis (IC), pairs/cointegration, ML models, optimizer |
| AI Agents | `/dashboard/agents` | Multi-agent investment committee, MCP tool gateway, guardrails |
| Market | `/dashboard/market` | Quotes + **sentiment** (fear & greed, news sentiment) + calendar + news |
| Monitoring | `/dashboard/monitoring` | Engine health, alerts + worldmonitor embed |
| Risk | `/dashboard/risk` | Guardrails, kill switch, position sizers (fixed-fractional/Kelly/ATR) |
| Automations | `/dashboard/automations` | No-code triggers (drawdown guard → close all + alert, news pause…) |
| Marketplace | `/dashboard/marketplace` | Strategy/signal listings, verified track records, leaderboard |
| Analytics | `/dashboard/analytics` | Trade journal (MFE/MAE, R-multiple), equity/drawdown, correlation matrix, public performance certificates |
| Feature Requests | `/dashboard/feedback` | Community board — post ideas, vote, track status (open/planned/shipped) |
| Settings | `/dashboard/settings` | Connections, integrations, notifications, billing (all $0 beta), bridge setup |
| Admin | `/dashboard/admin` | Users, kill switch, ops |

## Architecture

```
             ┌─────────────── REST API (23 routers) + WebSocket events ───────────────┐
             │                                                                        │
 data ─▶ lab ─▶ strategies ─▶ execution (OMS/EMS: TWAP·trailing·ladders) ─▶ brokers   │
  │        │                       │                                          + bridges │
  │        └──▶ backtest ◀─ quant ─┤ copying (leader/follower groups, partial close)  │
  │                                  │                                                  │
  └──▶ sentiment ─▶ ai (committee, MCP, guardrails) ─▶ automation ─▶ notifications    │
                                                                                      │
 analytics (journal, equity, overview) ◀── monitoring ◀── every engine ◀──────────────┘
```

Every engine lives in its own subfolder (`backend/app/engines/<name>/`), is
reachable only through the EngineHub and REST API, and talks to the others via
the EventBus. Adding an engine = one new subfolder + one registry line. See
`docs/ARCHITECTURE-V3.md` (contracts) and `docs/ROADMAP-V3.md` (130-task build
plan).

## Chronos Bridge (MetaTrader 5 / MetaTrader 4)

Our own bridge implementation (inspired by studying DWX ZeroMQ and mt5-httpapi,
fixing their bugs). The EA polls the backend over localhost HTTP+JSON:

- `POST /bridges/mt5/v1/hello` — terminal handshake (auth via `X-Chronos-Token`)
- `POST /bridges/mt5/v1/poll` — EA long-polls pending commands
- `POST /bridges/mt5/v1/ack` — execution results (request-id correlation)
- `POST /bridges/mt5/v1/events` — account/position/deal snapshots + order events

Fixes over the classics: token auth, reconnect/backoff, absolute-price SL/TP,
request IDs + client-order-id dedup, real event push (no polling-only), UTC
timestamps, broker symbol-suffix mapping, partial close by ticket.

EAs: `backend/app/bridges/mt5/ea/EmporionChronos.mq5` and
`backend/app/bridges/mt4/ea/EmporionChronos.mq4` — copy into the terminal's
`MQL5/Experts` (or `MQL4/Experts`), allow the backend URL in terminal options
(Tools → Options → Expert Advisors → Allow WebRequest), set the token input, attach.

## Integrations (40+ repos studied & wired)

Full matrix: `docs/integrations/INTEGRATION-MATRIX.md`. Highlights:

- **Functional now** — yfinance, ccxt (crypto CEX/DEX), vectorbt, TA libs,
  sklearn, alpaca-py, plus our own engines (backtester, quant, ML)
- **Optional (pip activates)** — qlib, ArcticDB, ib_insync, jesse, freqtrade,
  backtrader, Lean CLI
- **Sidecars (HTTP)** — OpenBB, hummingbot, worldmonitor (bundled)
- **Documented** — TradingAgents, ai-hedge-fund, RD-Agent, gs-quant, Kronos,
  nautilus_trader, FinRL, StockSharp, vnpy, QuickFIX (see adapters registry at
  `GET /api/v1/integrations`)

## Testing

```bash
cd backend && python -m pytest tests/ -q   # 438 passed
cd frontend && npx tsc --noEmit            # 0 errors
cd frontend && npx next build              # 26 routes
```

## Status

- Backend: 438 tests green, 14 engines, 24 routers, all endpoints live-tested (51-check smoke suite)
- Frontend: production build green, dark UI, shadcn/ui + lucide-react
- v3.2 (this release): copier-pro features (monitor-only mode, timed pause with
  auto-resume, per-symbol overrides, magic + comment filters, copy-delay window,
  copier templates), account sharing (scoped, revocable, no credential exposure),
  public performance certificates, feature-request board with voting —
  grounded in a 100+ repository research pass (`docs/RESEARCH-PASS.md`) and a
  static feature analysis of the TradersConnect web app
- Billing/notifications: fully wired, zeroed placeholders (beta — everything $0)
- Next up: `docs/ROADMAP-V3.md` §Deferred (FIX gateway, DEX signing, PAMM/MAM…)
