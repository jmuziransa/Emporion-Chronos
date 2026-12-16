# Roadmap — eight phases, thirty-four steps, numeric gates

> Master Plan §42 (Build Edition reading order), §61 (venue family
> placement), §62.2 (family gate extensions). Phase gates are exit criteria,
> not wishes — each is backed by a test class (§31) or a measured budget row
> (§22, Table 10/11).

## The phases

| Phase | Ends | What ships | Gate (numeric) |
| --- | --- | --- | --- |
| **0** | m0.9 | Copier options gap: symbol/magic/comment filters, lot refiner, delay controls, copier log streaming (§8); calendar alert path (§§4, 6, 57) | Calendar event alert delivered to a logged-in user within 2 s; delivery p99 2 s on 1,000 events |
| **0.5** | m2.3 | Data plane + chart: quality gate, rollup to Redis/Postgres/Parquet within one rollup tick; Node sidecar with unmodified LuxAlgo cores; AGPL decision recorded; WorldMonitor vendored (D52) | A script validates and paints; closed bar in all three stores within one rollup tick; Table 10 budget rows 1–2 instrumented |
| **1 — MLP** | m7.2 | Order rail, paper venue, adapter skeleton, MT5 fleet + bridge, copy engine v2, journal auto-feed, reconciliation, manual terminal (ticket, chart trading, panels, drawing tools, alerts, layouts, watchlists) | 2 machines / 4+ terminals; multi-group over one connection; deploy-to-venue with mapping; journal auto-feed ≤ 5 s; reconciliation 60 s cycles; market order chart→venue ack ≤ 500 ms p99; drag-modify round-trip 400 ms with visible rejection; risk calculator floors to broker step (calc_v5 fixture); alert from drawing within 2 s with escalation; onboarding deploys a starter strategy < 10 min |
| **2** | m14.1 | Bots + HFT lane, honest backtester (walk-forward, Monte Carlo, cost model, golden snapshots), tester report 2 s, visual optimizer, converters, AI assistant, notebooks, bar replay 100 ms, DOM, screeners 500 ms/200 symbols, heatmaps, correlation/seasonality, volume profile, leaderboards 800 ms, Match-Trader + TradeLocker adapters, copy fan-out 300 ms/32 followers, 300 WS subscribers 10 min, hardening (sandbox, ceremony, audit chain) | Walk-forward + Monte Carlo pinned; 5y M1 backtest 30 s / 50-symbol sweep 4 min; 1,000 combos < 5 min with fragility radius; converter round-trip on golden set; notebook cold start 3 s; replay lookahead probe fails as a fixture; 3 promotion dossiers; adapters' fixture suites green |
| **3** | m19.1 | No-code builder → Pine, options chain/GEX, community (profiles, ideas, chat, competitions, discovery), portfolio dashboard, tax exports, webhooks, templates, plugin SDK, prop-firm tools, marketplace v2 (70/30), MCP one-mount, PWA kill switch | Tax export 1-year CSV < 5 s with lot matching stated; attribution 2 s; webhook retries + dead-letter by fixture; plugin sandbox smoke render; competitions' rails enforced by fixture; audit chain verified over 30 days; DR drill < 60 min; load test at 250 users |
| **4** | demand-gated | cTrader, DXtrade — the trigger fires at 50+ connection attempts in 90 days or a firm partnership with 10 funded users (§61.3) | Same as Phase 2 adapters, per venue |
| **5** | — | Community + intelligence loop (ideas, open-book analytics, news) | rides Phase 3's gates |
| **Continuous** | — | Operate, verify, decide | a loop, not a finish line |

## The critical path (§61.4)

data plane → the terminal and the paper venue (the MLP) → the tester report
and editor experience (retention) → certificates and community (growth) — the
venue adapters ride Phase 2's back half; the family is deliberately *not* on
the critical path.

## Budget rows that gate (Table 10 + 11, excerpts)

- Venue stream frame → Redis write: **50 ms p99**
- Data-quality validation per tick: **5 ms**
- Redis publish → browser fan-out: **150 ms**
- Signal → venue ack, end to end: **500 ms** (relay accept 100 ms + venue ack 400 ms)
- Copy fan-out, leader fill → last follower intent: **300 ms** (150 ms P95 per D38)
- Alert delivery: **2 s**; escalation after 5 min unacknowledged
- Backtest 5y M1: **30 s** single, **4 min** 50-symbol sweep
- Screener 200 symbols: **500 ms** · Replay step: **100 ms** · Tester report: **2 s**
- Reconciliation: **60 s cycle**, full pass < 30 s, disagreement < 0.5% of cycles

## How this repo tracks the phases

Each phase lands as a series of commits prefixed `phase-N:` and its exit
criteria become tests under `backend/tests/` (unit + fixture classes) and
documented measurements under `docs/runbooks/`. The demand-gated venues keep
their counters implemented from day one (the connect form records the attempt
and says not-yet-supported, which *is* the demand signal).
