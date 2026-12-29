# ADR-0001: Greenfield build invariants

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** Owner (jmuziransa)

## Context

Emporion Chronos is being rebuilt completely from scratch on `main`. All
pre-existing code is preserved on the `backup` branch and must never be
checked out, read, diffed, copied, imported, or referenced during the
greenfield build — the new system is designed and implemented strictly from
the governing specifications, not from legacy code. The build proceeds in 18
sequential stages, each ending in a verified Done Check, a clean commit
(`stage-XX: <short title>`), and a hard stop.

The master specification fixes a set of constitutional invariants that every
commit must uphold. They are recorded here once so every later ADR, stage,
and PR can cite them instead of restating them.

## Decision

1. **One rail for every surface.** Every order intent — manual terminal,
   chart click, drag-modify, Pine strategy, bot in any language, copy-engine
   leg, MCP agent proposal (after human confirmation), competition account,
   and replay account — enters the execution relay and passes the 7
   fixed-order rails (ADR-0002). No component may call a venue order
   endpoint directly.
2. **No TradingView anywhere.** Vela (Apache-2.0 + NOTICE) replaces
   charting. Webhook ingress on trade-relay exists solely as the relay's
   native transport for internal platform services; no external third-party
   trading-signal webhooks are accepted.
3. **Sidecar isolation.** The Node 22 sidecar binds exclusively to
   `127.0.0.1`. It authenticates internal REST calls from the core and never
   receives, stores, or logs user API keys or broker passwords.
4. **Plaintext credential boundary (D17).** Per-user DEKs are sealed by a
   boot-env KEK that is never written to Postgres, Redis, or logs. Plaintext
   venue credentials exist only inside adapter process memory. TradeLocker
   passwords are destroyed immediately on disconnect.
5. **News monitoring is read-only (D52).** The news pipeline and
   WorldMonitor watch, classify, alert, and expose inputs to strategies and
   copy planners. Neither holds an order path. The legacy term "news
   trading" is retired everywhere.
6. **Instrument units everywhere.** Internal order quantities, positions,
   fills, divergence, and risk calculations are expressed strictly in
   instrument units, never lots. Lot conversion lives in instrument metadata
   for display and venue wire encoding only.
7. **Risk math floors, never rounds up.** Position sizing always floors to
   the venue's valid step size so actual risk never exceeds the risk budget.
8. **Multi-tenant from Day 1 (D13).** Every table, Redis key, Parquet path,
   stream channel, API token, and MCP grant scopes by tenant/user ID.
9. **No global trading day (D47/D49/D50).** Crypto runs 24/7. Every surface
   reads per-venue trading sessions and holiday calendars from the
   instrument registry. Daily-loss rail resets on the account's
   user-configurable day boundary (default UTC midnight).
10. **Paper-everywhere rule.** Paper trading is a default venue, not a
    separate mode. Paper, replay, competition, and prop-firm-sim challenge
    accounts use the exact same ticket, rails, journal, and quality gate with
    simulated money.
11. **Five sticky truth labels.** Every displayed value carries provenance:
    `declared`, `inferred`, `computed`, `simulated`, or `emulated`. Labels
    are never silently upgraded; transitions go through audited events.
12. **Optimistic UI banned on execution panels.** Positions and orders
    panels never show an order state the relay/venue has not confirmed.
13. **Agent proposes, human disposes.** MCP agents hold scoped verb+noun
    grants only. Order proposals stop at the human confirmation queue. No
    grant can ever expose credentials, alter live-trading permissions,
    change rail settings, or read another user's data.
14. **AGPL quarantine & WorldMonitor exception (D52).** PineTS and
    vela-pinets run solely in their isolated Node sidecar process or browser
    Web Worker. `monitoring/worldmonitor` (koala73/worldmonitor v2.11.9,
    pinned mirror commit `502a3b8`) is vendored unmodified (only REPORT.md
    authored), runs in its own Docker `monitor` profile, and is never
    rebranded (ADR-0003).
15. **Strict OSS exclusions.** Never install or vendor `vectorbt`
    (Apache-2.0 + Commons Clause), `backtesting.py` (AGPL-3.0), `pandas-ta`
    (unconfirmed license), or any GPL code (`hikyuu`). Enforced in CI by the
    license gate (`infra/scripts/check-licenses.mjs`).
16. **Two hardware-independent kill switches (D8).** *Stop new intents* and
    *flatten everything* (cancel all working orders + close-all), one tap
    each, effective within 1 heartbeat, surviving process restarts.
17. **Prop accounts default read-only & manual.** API existence is not
    permission. All newly connected prop/CFD accounts default to read-only
    and manual until the user attests `api_enabled`, `bots_allowed`, and
    `copying_allowed`.
18. **No silent downgrades or fabricated markets.** Disable unsupported
    order features with an inline reason ("disable-and-say-why"). Never
    synthesize DOM ladders, tapes, or footprints when a venue does not
    provide them.

Additionally, every stage commit must satisfy: zero secrets in code or logs;
zero direct browser-to-venue credentials; zero order paths bypassing the
relay; zero stubs, `TODO`s, or `pass`/`NotImplementedError` placeholders; and
zero references to the `backup` branch.

## Consequences

- The invariants are enforced mechanically where possible (CI secret scan,
  license gate, type strictness) and by review checklist otherwise
  (`.github/PULL_REQUEST_TEMPLATE.md`).
- Because lots never appear in internal math, sizing bugs cannot hide in
  lot-conversion ambiguity; conversion happens exactly once, at the venue
  wire.
- Because exits are always allowed and floors are strict, no risk-limit or
  rounding path can trap positions or exceed the user's risk budget.
- The backup-branch quarantine guarantees the greenfield build's provenance:
  every line on `main` traces to the specifications, not to legacy code.
