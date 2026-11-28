# Emporion Chronos — Backend

Python 3.11+ · FastAPI · SQLite (WAL) · pytest

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000     # http://localhost:8000/docs
```

## Run the tests

```bash
python -m pytest tests/ -q
```

97 tests cover: auth (register/login/refresh rotation/RBAC/API keys/WS tickets),
row-level isolation between users, account binding with encrypted credentials,
copier CRUD validation, all 5 sizing risk types, the 5-layer risk pipeline,
manual trading (orders/idempotency/close/partial/modify/reverse), full engine
copy cycles (open → mirror → SL/TP propagation → close legs → equity guard →
kill switch → loop protection → broken-follower isolation), the MT5 adapter
(both against httpx MockTransport and a **real local fake mt5-httpapi server**),
analytics, and the WebSocket event feed.

## API surface

| Group | Endpoints |
|---|---|
| Auth | `POST /auth/register` · `POST /auth/login` · `POST /auth/refresh` · `GET /auth/me` · `POST /auth/ws-ticket` · `POST /auth/api-keys` (admin) |
| Accounts | `GET/POST /accounts` · `GET /accounts/{id}` · `POST /accounts/{id}/sync` · `DELETE /accounts/{id}` |
| Copiers | `GET/POST /copiers` · `GET/PATCH/DELETE /copiers/{id}` · `GET /copiers/{id}/logs` · `GET /copiers/{id}/links` · `POST /copiers/{id}/copy-existing` |
| Trading | `GET/POST /orders` · `GET /positions` · `POST /positions/{id}/close` · `POST /positions/{id}/modify` · `POST /positions/{id}/reverse` |
| Analytics | `GET /analytics/overview` · `GET /analytics/equity-curve` · `GET /history/deals` |
| Market | `GET /market/sentiments` · `GET /market/calendar` · `GET /market/news` |
| Events | `GET /events/recent?since_id=` (polling) · `WS /events/ws?ticket=|token=` |
| Admin | `GET /admin/users` · `GET /admin/stats` · `GET /admin/copiers` · `POST /admin/kill-switch` |
| System | `GET /health` · `/docs` · `/openapi.json` |

Dual auth: `Authorization: Bearer <JWT>` for users, `X-API-Key` for the ops tier.
Foreign objects return **404, not 403** (no existence leaks).

## Config

Everything is env-driven with the `EMPORION_` prefix (see `.env.example`).
Dev secrets (JWT / Fernet) are auto-generated into `backend/.secrets/` — set real
values via env in production.

## Engine notes

- The copy engine runs an async loop (default 2 s) inside the FastAPI lifespan.
  `run_cycle()` is directly callable — that's what the tests and the
  `copy-existing` endpoint use.
- Copier legs carry an `EC-…` comment; the engine never re-broadcasts them
  (loop protection). Keep that in mind if you set a `custom_comment` — chaining
  copiers is intentionally disabled in v1.
- Equity guard runs every cycle for followers with a guard configured:
  floor breach or max-daily-loss breach → optional close-all → optional pause,
  always an audit log + `equity_guard.triggered` event.

## MT5 (mt5-httpapi)

`app/brokers/mt5.py` implements the full mapping to
[mt5-httpapi](https://codeberg.org/psyb0t/mt5-httpapi): URL routing
`/<broker>/<account>/…`, bearer auth, positions/orders/account/history,
client_order_id idempotency with duplicate detection, and retcode-aware
results. Point `EMPORION_MT5_BASE_URL` (or the account credential `base_url`)
at your mt5-httpapi nginx port.
