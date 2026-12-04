# Emporion Chronos — Backend

Python 3.11+ · FastAPI · SQLite (WAL) · pytest

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000     # http://localhost:8000/docs
```

## Architecture — engines (one folder per engine)

```
app/engines/
├── core/          shared models (ExecutionIntent, Signal, MasterEvent) + planner
├── copying/       CopyEngine — master→follower replication, sizing, equity guards,
│                  partial-close propagation, group copiers (follow the leader)
├── execution/     ExecutionEngine — smart order routing: TWAP slicing (twap.py),
│                  trailing stops + TP ladders (trailing.py), smart_orders state
├── strategies/    StrategyEngine — rule evaluation (rules.py: ma_cross, rsi,
│                  breakout, price levels, scheduled) → fills on the hooked account
├── monitoring/    MonitoringEngine — account health/latency, copier errors,
│                  engine liveness, alerts (monitor_alerts)
└── risk/          5-layer order pipeline: kill switch → blackout → caps →
                   daily loss → equity floor
```

All engines are owned by the `EngineHub` (`app/engines/__init__.py`), exposed as
`app.state.engines`, and supervised independently — each can be developed, tested
and updated in its own folder. `app.state.engine` is kept as a back-compat alias.

**The follow-the-leader flow**: strategies hook to a main account; the execution
engine fills there (optionally TWAP + trailing + ladder); the copying engine sees
the leader's position through the group copier and executes it on every member;
the monitoring engine watches all of it. Any service drives the same flow via REST.

## Database

The database code is in [`db/`](db/) and committed to git:
- `db/schema.sql` — canonical schema (loaded idempotently at startup)
- `db/migrations/` — forward migrations for older databases (auto-applied)
- `db/README.md` — how to recreate a fresh database

## Run the tests

```bash
python -m pytest tests/ -q
```

110 tests cover: auth (register/login/refresh rotation/RBAC/API keys/WS tickets),
row-level isolation between users, account binding with encrypted credentials,
copier CRUD validation, all 5 sizing risk types, the 5-layer risk pipeline,
manual trading (orders/idempotency/close/partial/modify/reverse), full engine
copy cycles (open → mirror → SL/TP propagation → **partial-close propagation** →
close legs → equity guard → kill switch → loop protection → broken-follower
isolation), the MT5 adapter (against httpx MockTransport **and a real local fake
mt5-httpapi server**), **groups (follow-the-leader fan-out, leader switching,
partial-close mirroring)**, **strategies (CRUD, signals, MA-cross execution on the
leader with group fan-out)**, **smart orders (TWAP slice fills, trailing stop
activation, TP-ladder partial closes, intent attachments)**, **monitoring
(overview, alerts, engine status)**, market quotes, analytics, and the WebSocket
event feed.

## API surface

| Group | Endpoints |
|---|---|
| Auth | `POST /auth/register` · `POST /auth/login` · `POST /auth/refresh` · `GET /auth/me` · `POST /auth/ws-ticket` · `POST /auth/api-keys` (admin) |
| Accounts | `GET/POST /accounts` · `GET /accounts/{id}` · `POST /accounts/{id}/sync` · `DELETE /accounts/{id}` |
| Copiers | `GET/POST /copiers` · `GET/PATCH/DELETE /copiers/{id}` · `GET /copiers/{id}/logs` · `GET /copiers/{id}/links` · `POST /copiers/{id}/copy-existing` |
| Groups | `GET/POST /groups` · `GET/PATCH/DELETE /groups/{id}` · `POST/DELETE /groups/{id}/members[/{account_id}]` · `POST /groups/{id}/leader` |
| Strategies | `GET/POST /strategies` · `GET/PATCH/DELETE /strategies/{id}` · `POST /strategies/{id}/start` · `POST /strategies/{id}/stop` · `GET /strategies/{id}/signals` |
| Smart orders | `POST /smart-orders/twap` · `GET/POST /smart-orders` · `GET /smart-orders/{id}` · `POST /smart-orders/{id}/cancel` |
| Trading | `GET/POST /orders` · `POST /trading/intents` (smart-routed) · `GET /positions` · `POST /positions/{id}/close` (partial via `volume`) · `POST /positions/{id}/modify` · `POST /positions/{id}/reverse` |
| Monitoring | `GET /monitoring/overview` · `GET /monitoring/alerts` · `POST /monitoring/alerts/{id}/resolve` · `GET /monitoring/engines` |
| Analytics | `GET /analytics/overview` · `GET /analytics/equity-curve` · `GET /history/deals` |
| Market | `GET /market/quotes` (worldmonitor-backed) · `GET /market/sentiments` · `GET /market/calendar` · `GET /market/news` |
| Events | `GET /events/recent?since_id=` (polling) · `WS /events/ws?ticket=|token=` |
| Admin | `GET /admin/users` · `GET /admin/stats` · `GET /admin/copiers` · `POST /admin/kill-switch` |
| System | `GET /health` (all 4 engine statuses) · `/docs` · `/openapi.json` |
