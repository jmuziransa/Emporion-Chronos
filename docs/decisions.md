# Decisions Register

> Appendix H of the Master Plan: every decision D1–D52, plus the build-time
> decisions this repo adds. A D-number is stable; a later decision that
> reverses an earlier one cites it. Decisions land in the sections named.

## Owner decisions (Appendix H, D1–D52)

| ID | Topic | Decision |
| --- | --- | --- |
| D1 | Bridge resilience | Hot-standby second bridge machine with automatic failover; the bridge is never a single point of failure for MT5 order flow |
| D2 | Prop adapter order | Match-Trader built first (owner's pick), then TradeLocker; cTrader and DXtrade keep their queue positions behind them |
| D3 | Attestation conflicts | Platform subscription fields win; the firm rulebook is advisory and shown as a warning when the two disagree |
| D4 | Pine v5/v6 | One editor, no version banner: the compiler reads `//@version=N` and runs the matching engine; both supported |
| D5 | Shadow A/B window | 20 trading days default, extendable per strategy class (60 days for D1+) |
| D6 | Marketplace payouts | Threshold set per payout provider when chosen; no platform-level threshold |
| D7 | News dual-failure | GDELT added as third calendar source; the calendar degrades to free sources before it goes dark |
| D8 | Kill switch scope | Two switches: "stop new intents" and "flatten everything" (cancel working orders at venues); both one tap, relay-effective within one heartbeat |
| D9 | Backfill day-one scope | Everything in Table 14 immediately (crypto, MT5 forex, …), not a lazy subset |
| D10 | Tax methods | FIFO/LIFO/specific-id selectable on every export to every user; jurisdiction labeling is the user's declaration |
| D11 | Idea-feed cold start | New users rank on their paper certificate until a live record exists; no time-decay boost |
| D12 | Free tier hard limit | Live-venue connections capped at 1; paper trading unlimited |
| D13 | Launch user base | Private platform now, public later; multi-tenant design from day 1 |
| D14 | First production market | All three market classes phased in parallel (forex/CFD via MT5 + props, crypto, US equities); prop adapters lead |
| D15 | ONE location | Stays local on owner infrastructure; geo-optimization is post-deployment |
| D16 | MT5 bridge protocol | WebSocket + JSON first; ZeroMQ PUSH/PULL documented as the HFT-phase upgrade path |
| D17 | Credential handling | Envelope-encrypted at rest, sessions auto-renew, plaintext only inside adapter process memory |
| D18 | Live risk defaults | Prop-firm presets as defaults (5% daily loss / 10% total drawdown triggers halt), full user override |
| D19 | Copy-trade scope | Same-broker copying at launch; cross-broker sizing engine is phase 2 |
| D20 | News sentiment | Tiered: rules/keyword scoring on all news; LLM deep-read only on high-impact events (news-depth only, no strategy gates) |
| D21 | AI assistant backend | External LLM API with a monthly cost cap |
| D22 | Payments | No payments at launch, free beta; rails chosen in the monetization phase |
| D23 | Economic calendar | Free API + heavy caching now; paid provider when revenue justifies |
| D24 | Alert channels | In-app + email at launch; Telegram and webhooks later |
| D25 | Monitoring | Self-hosted Prometheus + Grafana + Loki on ONE (~1–2 GB RAM reserved) |
| D26 | Deploy method | Rolling updates with automatic rollback if health checks fail |
| D27 | CI/CD | GitHub-hosted runners, deploy over SSH; zero CI load on ONE |
| D28 | Data retention | Keep everything forever: Parquet grows unbounded; capacity monitored, alerts at 75%; archive splits to NAS/object storage when the host outgrows itself |
| D28b | Disk growth | No retention deletion ever; provisioning runbook |
| D29 | Plugin SDK | WASM runtime: fast, sandboxed, language-agnostic |
| D30 | Vela repos | Fork + regular rebase upstream; patches stay clean and portable |
| D31 | Adapter build order (final) | Match-Trader first, TradeLocker second (confirmed), then cTrader, then DXtrade; demand gates stay armed |
| D32 | ONE hardware | Design for peak performance; hardware is procured to meet the budgets, not the reverse |
| D33 | Local LLM | No local model at launch; rules-based fallback runs locally, external API opt-in only |
| D34–D36 | Strategy gates (swing/intraday/HFT) | **No gate.** The platform sets no numeric gates on any strategy class; users run what they want; the dossier informs, never decides |
| D37 | HFT stage budgets | P99 in-process Rust on ONE: tick→signal ≤ 1 ms, signal→order ≤ 3 ms, tick→order ≤ 5 ms, ack ≤ 50 ms, jitter ≤ 2 ms; release rule: no release regresses any budget > 10% vs baseline |
| D37b | Latency budget fallback | Budgets are targets, not launch blockers; a miss is re-derived from 1.5× the observed baseline and tracked |
| D38 | Copy replication target | Leader fill → follower order ≤ 150 ms P95, up to 50 followers per leader |
| D39 | News capacity | Full GDELT firehose + historical backfill, up to 1M articles/day design capacity |
| D40 | Backtest speed | No fixed budget at launch; the first benchmark locks the Table-10-style row |
| D41 | Monetization trigger | Manual decision by the owner; no automatic numeric trigger |
| D42 | RPO/RTO | RPO ≤ 5 min (WAL/PITR), RTO ≤ 30 min; daily encrypted offsite backups (2 providers, 35-day retention); monthly restore drill ≤ 45 min; **outage windows are auto-backfilled from venue history so the record has no gaps** |
| D43 | Exposure | Port-forward + Caddy reverse proxy + Let's Encrypt |
| D44 | Same-broker copy target | 150 ms P95, 50 followers (same numbers as the general target) |
| D45 | News sources (final) | Free-first: GDELT + curated RSS at launch; paid APIs when traffic justifies |
| D46 | Copy sizing engine | Same-broker at launch; cross-broker lot/contract/quantity conversion deferred to phase 2 |
| D47 | Trading-hours alignment | Continuous pipeline; session-aware logic follows each venue's calendar, not a global trading day |
| D48 | Free tier details | Live connections capped at 1, paper unlimited, all safety surfaces free |
| D49 | Session/copy interplay | Copy groups follow the leader's venue session; follower fills recorded with their own venue's clock |
| D50 | Hours-of-operation | Always on (crypto 24/7); no global trading-day assumption anywhere in the codebase |
| D51 | TradeLocker priority | TradeLocker confirmed as the second prop adapter, behind Match-Trader |
| D52 | WorldMonitor adoption | koala73/worldmonitor (AGPL-3.0) adopted whole and unmodified: vendored at `monitoring/worldmonitor` (v2.11.9, pinned mirror commit `502a3b8`), self-hosted in the monitor compose profile (app, Redis, redis-rest, relay; host port 3080). Powers the Monitoring embed and the Market section's quotes via the same-origin proxy (5-min cache, keyless fallback). No file inside the vendored tree is modified; updates are mirror re-syncs. Conditions: own process, unmodified serving, no linking |

## Build-time decisions (this repo)

| ID | Topic | Decision | Reasoning |
| --- | --- | --- | --- |
| B1 | AGPL gate (Plan §11) | **Option B**: the sidecar glue (thin FastAPI-to-Node proxy, config, supervision) is published under AGPL-3.0 with source offered; the Python core stays proprietary behind the process boundary | Option A (commercial pinets license) requires a purchase that has not been made; Option B is the plan's zero-cost fallback with an ongoing obligation. Switching to Option A later is a license-file swap, not an architectural change |
| B2 | `market-trackers-data` in `assistance/` | The CC0 daily-dump repository (~2 GB of data) is **not** vendored into git; `assistance/market-trackers-data.md` documents the fetch pattern (one URL per file, RSS, manifest) and the pipeline fetches at runtime | Plan §47.2 installs/pulls living data rather than vendoring; the dumps are re-generated daily upstream and available keyless |
| B3 | Test-harness stores | SQLAlchemy 2.0 with Postgres in production (compose) and SQLite in CI; fakeredis replaces Redis in CI | No Docker in the CI sandbox; the plan's §31 requires the suite to run on every merge, so the record layer must be testable without infrastructure. Production compose pins Postgres + Redis |
| B4 | Repo baseline | The fresh build starts from an empty `main` (commit `7254a89`); the previous platform iterations (V1/V2) remain browsable on the `legacy-code` branch for pattern reference | Owner's reorganization; Plan §2.1 describes the existing platform and §46.9's migration discipline — where V2 code is lifted, the commit message names it |
