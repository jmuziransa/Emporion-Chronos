# Recovery Notes — how Emporion-Chronos came back from the dead

## What happened

The original project (`f:/workspace/trading-bot`) was lost in a disk wipe. The only
surviving artifact was an **opencode session backup** (`opencode-20261128T042548Z-1-001.zip`)
containing `opencode.db` — the SQLite database where opencode stores every session,
prompt, tool call and tool output.

## How it was recovered

1. **Extracted the archive** → `opencode.db` (~29 MB + 10 MB WAL).
2. **Mined the sessions** for the `trading-bot` project directories:
   - `ses_e39ce31e9ffec5PTvaN0z1o4dY` — "Copy trading feature integration" (649 messages)
   - `ses_e2631eae9ffdQFhOGeL65jKIrk` — "Continutation" (117 messages)
   - `ses_e25adfa15ffe4S6kkSVQ0kspco` / `ses_e25adfa19ffeaM0htRHm51BwiC` — planned T1/T2 tasks
3. **Replayed 352 tool writes/edits** (write → full content, edit → old/new string
   replacement) to reconstruct **110 files / ~12,500 lines** of the original backend —
   all of which compiled clean against `py_compile`.
4. **Recovered the memory files** (`.claude/memory/projects/trading-bot.md`, `topics/*`)
   which documented the architecture, test status (69 execution + 44 legacy tests),
   gotchas, and the approved multi-phase plans (00-overview … 05-marketing-launch).

## What the original had

```
backend/copy-trading/   copytrading engine (engine, planner, executor, reconciler,
                        historydb, voluming, matchtrader/, tradelocker/)
backend/execution/      order service, positions commands, broker adapters, risk pipeline
backend/api/tradeapi    FastAPI gateway (X-API-Key, idempotency, event WS)
```

Plus decisions locked in the plan files: multi-user from day one, JWT + RBAC +
row-level isolation, Turborepo frontend with server-side proxying, SQLite-now /
Postgres-later.

## What Emporion-Chronos changes

- **One coherent backend** instead of three overlapping sub-projects: the engine,
  execution logic and API are consolidated into `backend/app` with the same
  invariants (engine owns all broker connections, API is a thin translator).
- **Multi-user auth implemented** (the #1 remaining item from the recovered plans):
  JWT + refresh rotation, roles, encrypted broker credentials, per-user isolation.
- **Copiers became database entities** with the full TradersConnect feature surface
  (5 risk types, filters, symbol mapping, hours, equity guard, reverse, copy-existing,
  expiry, strict close, logs) instead of a config.yaml-driven single-tenant engine.
- **MT5 integration** via mt5-httpapi (new adapter, hardened, tested against a live
  fake mt5-httpapi server).
- **Frontend actually built** (the original only had plans): Next.js 16 single-page
  dashboard wired to every backend endpoint through httpOnly-cookie proxies.
- **Fresh test suite**: 97 tests, all green, including full copy-cycle, equity-guard
  and kill-switch coverage.

The recovered original code remains available at the recovery location if ever needed;
Emporion-Chronos is its successor, not a copy.
