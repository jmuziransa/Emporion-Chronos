# Architecture — the Five Tiers

> Master Plan §12 (How Everything Works), §21 (Carried Forward, Updated).
> This document is the codebase's contract with the plan.

## The tiers

```
Tier 1  Browser          the terminal (Next.js), Vela charts, Pine runs
                        client-side in a Web Worker; zero client-side trust
Tier 2  Node sidecar     localhost-only; Vela + PineTS unmodified behind
                        interfaces; headless validation + backtests
Tier 3  Python core     FastAPI: engines, relay, adapters, vault, audit
                        chain, alert engine, backtester, bot pool
Tier 4  Data plane      Postgres (record) · Redis (hot) · DuckDB (analyst)
                        · Parquet (immutable archive)
Tier 5  Venues/terminals adapters (paper, Match-Trader, TradeLocker, MT5
                        bridge, crypto, US equities) · Windows terminal
                        machines running the agent
```

**Tier rules (never violated):**

- The sidecar is localhost-only; the core is the only thing that talks to it.
- Credentials live in the core's vault (envelope-encrypted); the sidecar and
  agents never see plaintext.
- Every order path goes through the relay rails — no surface has a privileged
  controller, including the manual terminal.
- The browser runs code the user receives anyway (Vela, the Pine Web Worker),
  so nothing server-proprietary executes client-side.

## The data plane (§12.2, §50)

One pipeline, three stores, one direction:

- **Redis — seconds old.** Per-instrument tick rings (fixed-size hot window),
  forming bars, the DOM ladder, live account state. The only live source;
  nothing polls a venue from the frontend, ever.
- **Postgres — the record.** Bars that closed, orders, fills, positions, the
  journal, certificates, the audit chain. ~60 domain tables; `fills` and
  `bars` are monthly RANGE-partitioned; nothing is ever deleted (D28).
- **Parquet — the archive.** Immutable per-instrument/day partitions written
  through the quality gate on schedule; the backtester, replay, notebooks and
  DuckDB federation read only from here. Five-year backtests never touch
  Postgres or load files into Python memory — DuckDB scans the partitions.
- **DuckDB — the analyst.** Federation over Parquet: heatmaps, correlation,
  seasonality, volume profile composites, attribution, screener history.

The **quality gate** sits between every venue and Redis (§27.1, §50.1): tick
sequence and gap checks, outlier rejection (10× the 60s median size, 5%
price deviation defaults), cross-venue sanity (1% disagreement), corporate
actions with dual views. A rejected tick is quarantined with its reason, never
dropped. Each instrument is in exactly one quality state — `healthy`,
`degraded` (staleness badge), `quarantined` (frozen last-good), `halted` (no
source) — and every surface consumes the state rather than guessing (§50.5).

**Tick grammar (§50.6):** `instrument, timestamp (UTC ms + venue offset),
bid, ask, last, volume, source_connection_id` — versioned; the archive stores
by grammar version. Depth (DOM) is a separate stream with its own grammar.

**Rollups (§50.2):** ticks accumulate per active timeframe; on close, the bar
is written to Postgres and appended to the Redis bar cache — idempotent and
re-computable, recomputation always a data-quality event, never a silent
overwrite.

## The order rail (§18, §48)

Every surface — chart, ticket, Pine strategy, bot, copy leg, MCP agent,
competition — enters at **intent formation**: venue, account, instrument,
side, type, quantity, prices, protective orders, time-in-force, plus a
globally unique **client order id** generated at birth. The relay applies
seven checks **in fixed order**:

| # | Rail | Rule |
| --- | --- | --- |
| 1 | Allowlist | venue-instrument explicitly allowed; **exits always allowed** |
| 2 | Position cap | account's max open positions |
| 3 | Daily loss cutoff | equity curve for the trading day vs limit; breach stops entries, exits pass |
| 4 | Duplicate protection | client order id vs recent ids |
| 5 | Trading hours | instrument's session from metadata |
| 6 | Order ceiling | orders per day per account (runaway-bot backstop; counts the order once even under partial fills) |
| 7 | Kill switch | account/venue/platform levels, checked last so nothing races it |

A rail rejection names the rail and the remedy (§48.9); venue rejections map
to the normalized taxonomy (`insufficient-margin`, `market-closed`,
`invalid-price`, `invalid-size`, `rate-limited`, `auth-expired`,
`duplicate-rejected`, `venue-rule`, `unknown`) with the native code preserved
(§45.15).

**Postgres is written as the fill happens** — append-only — and the journal
picks it up in the same motion (auto-feed within 5 s of a fill, §17.1).

## The adapter skeleton (§45)

Every venue adapter implements the same eight surfaces: orders
(place/modify/cancel/close, idempotent under client order ids), positions,
history, the quote stream, the account stream, instrument metadata,
reconciliation, and the **capability declaration** — the machine-readable
statement (order types, OCO, trailing, hedging/netting, partial close, rate
ceilings) that the ticket consumes for the disable-and-say-why rule.

Module map: `transport` (connection, heartbeat, reconnect, rate telemetry) ·
`codec` (pure, unit-testable translation) · `capability` (declaration fetch
and publish) · `state` (crash-recoverable bookkeeping) · `fixture`
(record/replay harness). Fixtures are recorded from demo environments and
replayed in CI (§45.6) — a venue drift shows up as a red test, not a live
incident.

## The copy engine (§15, §46, §49)

Account-generalized (an MT5 terminal is an account with a terminal
transport): leader-diff over the account stream → group rails → per-leg rails
→ sizing (fixed / multiplier / risk-% / equity-proportional with
contract-size ratios from the mapping profile) → mapping → apply through the
relay as ordinary intents. Divergence is **displayed, not punished**; recovery
is explicit `resync` (real trades, one confirmation) or `rebase` (zero
trades, baseline reset). A netting follower holds a netted shadow of a
hedging leader (§46.5). Crash recovery never auto-resyncs or replays
in-flight intents (§46.8).

## Security core (§21, §23, §56)

- **Envelope encryption** — per-credential data keys sealed by a master KEK
  the database never holds; 90-day DEK rotation, annual KEK ceremony.
- **Live-trading ceremony** — step-up 2FA, typed phrase, per-venue scope,
  signed acknowledgment, 24-hour cooling delay; decays after 180 days.
- **Kill switch** — two switches (`stop new intents`, `flatten everything`),
  fail-safe on crash (a kill-switch-on crash stays killed).
- **Tamper-evident audit** — hash-chained `relay_events`, anchored off-host
  at backup time; covers intents, rail decisions, fills, corrections,
  permissions, ceremonies.
- **Bot sandbox** — per-run isolation with CPU/memory/loop budgets; no
  egress except the relay and adapters by allowlist; notebooks share the
  archive, never the kernel.

## Standing rules

- **Versioned sections cite the plan** — every module's docstring names the
  plan section it implements.
- **Golden snapshots** pin every numeric output; CI fails on metric drift.
- **No synthesized market data**: a venue without depth gets a greyed DOM
  with the reason; a feed without trades gets no tape (§35.3, §38.5).
- **Accessibility & i18n are flows**: keyboard-complete trading, live-region
  tables, string-externalized UI.
