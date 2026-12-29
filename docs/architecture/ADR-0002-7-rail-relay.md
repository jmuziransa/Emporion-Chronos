# ADR-0002: The 7-rail Execution Relay (sole order path)

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** Owner (jmuziransa)

## Context

The platform serves many order-intent surfaces (manual terminal, chart
clicks, drag-modifies, Pine strategies, bots, copy-engine legs, MCP agent
proposals after confirmation, competition and replay accounts) across many
venues with wildly different capabilities. Without a single authority,
per-surface and per-venue order logic would fragment risk controls and make
auditability impossible.

## Decision

Exactly **one component** — the execution relay — is allowed to dispatch or
modify orders on venues. It enforces a **fixed-order pipeline of 7 rails**;
every intent carries a unique `client_order_id` (idempotency key) generated
at formation:

| Rail | Name | What it enforces |
| ---- | ---- | ---------------- |
| 1 | Auth / Scope | Account authentication, session validity, venue-instrument allowlist for the account (exits always allowed — never trap positions), position caps per account |
| 2 | Kill Switch | Global/venue/account/strategy stop-new-intents state — fail fast with no side effects |
| 3 | Idempotency | `client_order_id` dedup against recent IDs and the DB unique index; a replayed intent is rejected as duplicate, never double-placed |
| 4 | Risk / Sizing | Lot floor (never round up), margin, daily-loss cutoff (prop preset 5% daily / 10% total drawdown, D18, user-overridable), notional caps; exits always allowed; reset requires audited ack + cooldown |
| 5 | DQ / Session | Instrument FSM must be `LIVE`; spread sanity; per-venue session & holiday calendar (no global trading day) |
| 6 | Rate / Throttle | Venue & account rate limits, orders-per-day runaway ceiling (counted once per intent, never per partial fill), developer-program guards |
| 7 | Signed Dispatch & Immutable Audit | Kill-switch re-verification immediately before dispatch (closing the race window), signed dispatch, immutable hash-chained audit entry, ack within ≤ 400 ms |

The kill switch is therefore evaluated **twice**: early at Rail 2 (cheap
fast-rejection, no side effects) and again as the authoritative final check
inside Rail 7 before signature ("checked last so no earlier pass can race
it"). A rejection at any rail is a **rail rejection** from a distinct catalog
(allowlist, position-cap, daily-loss, duplicate, hours, order-ceiling,
kill-switch), always presented with its exact remedy — and kept distinct in
the UI from normalized **venue-side errors** (insufficient-margin,
market-closed, invalid-price, invalid-size, rate-limited, auth-expired
(never auto-retried), duplicate-rejected (relay missed it first — S3
finding), venue-rule, unknown), which always keep the native venue code
attached.

**Latency budgets:** bot signal → relay accept ≤ 100 ms p99; relay accept →
venue ack ≤ 400 ms p99; signal → venue ack E2E ≤ 500 ms p99.

**Lifecycle:** orders move `PENDING → DISPATCHED → WORKING → PARTIAL →
FILLED | CANCELLED | REJECTED`, plus **`UNKNOWN`** for timeouts/disconnects
mid-flight — resolved by the reconciler against venue truth, never guessed.
Modify is in-place where the venue declares support, otherwise cancel +
replace as two linked intents. Chart drag-modify fires only on release.
Cancel racing a fill resolves to venue truth (too-late-with-fill). OCO is
native where supported, else **emulated** as two working orders with an
explicit non-atomic risk warning (truth label: `emulated`). Trailing stops
are native where declared, else platform-side tick-driven emulation that
trails only while the platform is up (tracked in the incident list). Partial
fills are recorded one-by-one; never rounded to whole lots.

**Concurrency:** the relay serializes per account; last-writer-wins on
modifies with optimistic version-lock warning in the UI;
strategy/bot exclusivity per (account, instrument) — the copy overlay is the
only sanctioned multi-writer; human manual flatten outranks machine
mid-flight.

The relay houses both kill switches (D8) — *stop new intents* and *flatten
everything* — which survive process restarts, and the reconciler, which runs
every 60 s per venue (< 30 s full pass; < 0.5% disagreement target) across
three sources (relay ledger, Postgres positions, venue truth), correcting
platform → venue truth only (never reversing), classifying mismatches as
orphan / stale / quantity_mismatch / unknown_fill, every correction
hash-chained to the audit log with truth labels.

## Consequences

- New order surfaces are cheap and safe: they only need to form valid
  intents; every safety property is inherited from the pipeline.
- Rail order is fixed; reordering or skipping rails is a build violation.
  Tests must exercise every rail's pass and reject paths, plus the worked
  sizing fixture ($10,000 equity, 1% risk, 15-pip EURUSD stop → raw 0.6667
  floored to 0.66 lots, $99 risk, $71,565 notional, $2,386 margin @ 30×).
- A Postgres outage halts all trading relay-wide (record outranks
  availability) while Redis serves read-only charts; recovery is
  reconciliation-first.
- The Phase 3 Rust HFT lane (ADR-governed later) mirrors these rail
  invariants in-process and auto-trips back to this relay at 1.5× latency
  regression — the relay remains the semantic reference implementation.
