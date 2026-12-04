# Emporion-Chronos — Database (`backend/db/`)

This folder **is committed to git** and holds all database code:

```
backend/db/
├── schema.sql                 # canonical SQLite schema (source of truth)
├── migrations/
│   └── 002_groups_strategies_smart_orders.sql
├── seed.py                    # demo seed (demo user, accounts, group, strategy)
└── README.md                  # this file
```

## How it loads

`app/database.py`:

1. executes `db/schema.sql` at startup — every statement is
   `CREATE TABLE IF NOT EXISTS`, so it is **idempotent** on existing databases;
2. runs `_migrate()` — lightweight forward migrations for databases created
   by older builds (e.g. `ALTER TABLE copiers ADD COLUMN group_id`) and records
   each applied migration in `schema_migrations`.

The runtime database file is `backend/emporion.db` (SQLite, WAL mode). The
binary itself is gitignored (it contains user data); everything needed to
recreate it 1:1 lives in this folder.

## Recreating a fresh database

```bash
cd backend
rm -f emporion.db emporion.db-wal emporion.db-shm
python -c "from app.database import Database; Database()"   # applies schema.sql
python db/seed.py                                           # optional demo data
```

Or simply start the backend — `EMPORION_SEED_DEMO=1` (default) seeds a demo
user, paper accounts, a group with a leader and a starter strategy on a fresh
database.

## Schema overview

| Area | Tables |
| --- | --- |
| Auth | `users`, `refresh_tokens`, `api_keys` |
| Accounts | `broker_accounts` (paper / MT5 / TradeLocker / Match-Trader) |
| Copier | `copiers`, `copier_followers`, `copy_links`, `copier_logs` |
| Groups (follow-the-leader) | `account_groups`, `account_group_members` — a group with a leader auto-syncs a copier (`copiers.group_id`) whose master is the leader |
| Strategies | `strategies`, `strategy_signals` — strategies hook to a main account; fills fan out via the group copier |
| Smart orders | `smart_orders` — TWAP schedules, trailing stops, TP ladders |
| Trade mirrors | `orders`, `positions`, `deals` |
| Monitoring | `monitor_alerts` (severity, source, code, payload, resolved_at) |
| Infra | `events`, `equity_snapshots`, `engine_state`, `schema_migrations` |

## Migrating an existing database

Just start the new backend against the old `emporion.db` — the migration
runner applies `002_groups_strategies_smart_orders` automatically and records
it in `schema_migrations`. To add a future migration: write
`migrations/NNN_name.sql`, add a matching record in `_migrate()`, and extend
`schema.sql`.
