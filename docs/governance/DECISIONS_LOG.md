# Decisions Log (D1–D52)

Repo-local mirror of Appendix H of the Emporion Chronos Master Build Plan.
These decisions are **binding**: where any other text (older plan sections,
issues, discussions) overlaps or conflicts with a D-ID, the D-ID governs.
Cite the relevant D-ID in every PR that implements or touches one.

| ID | Topic | Binding decision |
| ---- | ---- | --------------- |
| D1 | Bridge resilience | Hot-standby 2nd Windows MT5 bridge machine with automatic failover. |
| D2 | Prop adapter order | Match-Trader first (owner's pick), then TradeLocker; cTrader and DXtrade behind them in queue. |
| D3 | Attestation conflicts | Platform subscription fields win; firm rulebook is advisory and shown as a warning when disagreeing. |
| D4 | Pine v5/v6 | One editor, no version banner; compiler reads `//@version=N` from source (v6 tagged experimental). |
| D5 | Shadow A/B & sandbox | Shadow A/B default 20 trading days (60 for D1+); Firecracker microVM sandbox (~125 ms cold start, egress allowlist). |
| D6 | Marketplace payouts | Payout threshold set per payout provider when chosen (no platform-level threshold); 70/30 split. |
| D7 | News dual-failure | GDELT added as 3rd calendar source so calendar degrades to free sources before going dark. |
| D8 | Kill switch scope | Two switches: **stop new intents** and **flatten everything**; one tap each, effective within 1 heartbeat. |
| D9 | Backfill day-one scope | Backfill everything in Table 14 immediately (crypto, equities, MT5 forex, events, CC0 open book). |
| D10 | Tax methods | FIFO, LIFO, and specific-id all selectable on every export; jurisdiction is user-declared. |
| D11 | Idea-feed cold start | New users rank on paper-trading certificate until a live record exists; no time-decay boost or newcomer slot. |
| D12 | Free tier hard limit | Paper trading unlimited; live-venue connections capped at 1 on free tier; all safety surfaces free. |
| D13 | Launch user base | Private now, public later; strict multi-tenant isolation from Day 1. |
| D14 | First production market | All 3 market classes phased in parallel (forex/CFD via MT5+props, crypto via Bybit/Binance, US equities via Alpaca). |
| D15 | ONE location | ONE stays local on owner infrastructure; geo-optimization is post-launch. |
| D16 | MT5 bridge protocol | WebSocket + JSON first; ZeroMQ PUSH/PULL documented as HFT-phase upgrade path. |
| D17 | Credential handling | Envelope-encrypted at rest (per-user DEK sealed by boot-env KEK), plaintext only in adapter process memory. |
| D18 | Live risk defaults | Prop-firm presets (5% daily loss / 10% total drawdown halt), full user-override panel. |
| D19 | Copy-trade scope | Same-broker copying at launch; cross-broker sizing engine deferred to Phase 2. |
| D20 | News sentiment | Tiered: rules/keyword on all news; capped external LLM API opt-in on high-impact only. |
| D21 | AI assistant backend | External LLM API with a monthly cost cap. |
| D22 | Payments | No payments at launch (free beta); rails chosen in monetization phase. |
| D23 | Economic calendar | Free API + heavy caching now; paid provider when revenue justifies. |
| D24 | Alert channels | In-app + email at launch; Telegram and webhooks later. |
| D25 | Monitoring stack | Self-hosted Prometheus + Grafana + Loki on ONE (~1–2 GB RAM reserved). |
| D26 | Deploy method | Rolling updates with automatic rollback if health checks fail. |
| D27 | CI/CD | GitHub-hosted runners deploying over SSH; zero CI load on ONE. |
| D28 | Data retention | Keep everything forever in Parquet; no archive retention deletion. |
| D28b | Disk growth | Capacity alert at 75% with provisioning runbook; split archive tier to NAS/object storage when host fills. |
| D29 | Plugin SDK | WASM runtime: fast, sandboxed, language-agnostic, render-only, no order shapes. |
| D30 | Vela repos | Fork + regular rebase on upstream; patches stay clean and portable. |
| D31 | Adapter order (final) | Confirms D2: Match-Trader first, TradeLocker second, cTrader & DXtrade demand-gated (50/90d or ≥10 funded). |
| D32 | ONE hardware | Design for peak performance; procure hardware to meet budgets. |
| D33 | Local LLM | No local model at launch; rules-based fallback locally, external capped LLM API opt-in only. |
| D34 | Swing gate | No numeric gate. Paper-to-live dossier is information-only. |
| D35 | Intraday gate | No numeric gate. Paper-to-live dossier is information-only. |
| D36 | HFT gate | No numeric gate. D37 latency budgets are targets (D37b), never launch blockers. |
| D37 | HFT stage budgets | P99, in-process Rust on ONE: tick→signal ≤ 1 ms, signal→order ≤ 3 ms, internal tick→order ≤ 5 ms, E2E ack ≤ 50 ms (network-dep), jitter ≤ 2 ms. Max 10% regression vs baseline. |
| D37b | Latency fallback | If live baseline misses target, re-derive target at 1.5× observed baseline and track it. |
| D38 | Copy replication | Leader fill to follower order ≤ 150 ms P95, up to 50 followers/leader at launch. |
| D39 | News capacity | Full GDELT firehose + historical backfill, up to 1M articles/day. |
| D40 | Backtest speed | No fixed budget at launch; first benchmark locks the SLA row. |
| D41 | Monetization trigger | Manual owner decision; no automatic numeric trigger. |
| D42 | RPO/RTO & DR | RPO ≤ 5 min (continuous WAL/PITR), RTO ≤ 30 min (full ONE recovery), daily encrypted offsite backups to 2 independent providers (35-day retention), monthly restore drill ≤ 45 min, auto-backfill outage windows with zero gaps before reconciliation resumes trading. |
| D43 | Exposure | Port-forward + Caddy reverse proxy + Let's Encrypt on local ONE. |
| D44 | Same-broker copy | Confirms D38 (≤ 150 ms P95, 50 followers/leader); same-broker is launch scope. |
| D45 | News sources (final) | Free-first: GDELT + curated RSS at launch; paid news APIs when traffic justifies. |
| D46 | Copy sizing engine | Same-broker only at launch; cross-broker sizing deferred to Phase 2. |
| D47 | Trading-hours alignment | Crypto 24/7 + equities/forex sessions; continuous pipeline following per-venue calendars. |
| D48 | Free tier details | 1 live-venue connection cap, unlimited paper trading, all safety surfaces free. |
| D49 | Session/copy interplay | Cross-venue copy groups follow leader's venue session; follower fills record own venue clock. |
| D50 | Hours of operation | Always on; no global trading-day assumption anywhere in the codebase. |
| D51 | TradeLocker priority | Confirms D31: TradeLocker is the second prop adapter built, behind Match-Trader. |
| D52 | WorldMonitor adoption | koala73/worldmonitor (AGPL-3.0) v2.11.9, mirror commit 502a3b8 (jmuziransa/worldmonitor, 10,850 files, 241 MB) vendored unmodified at `monitoring/worldmonitor/`; monitor compose profile (4 containers, port 3080, ~2 GB RAM, 4 secrets); iframe at `/dashboard/monitoring`; same-origin quote proxy (5-min cache, public fallback). |

## Frequently-cited compound rules

- **Prop/CFD adapter order & demand gates (D2 + D31 + D51):** Match-Trader
  first, TradeLocker second; cTrader & DXtrade demand-gated behind
  **50 distinct connection attempts in 90 days OR one firm partnership with
  ≥ 10 funded users**.
- **Copy launch scope (D19 + D38 + D44 + D46):** same-broker,
  ≤ 150 ms P95 at up to 50 followers/leader.
- **News sources & capacity (D7 + D39 + D45):** GDELT (`gdelt_events`) +
  curated RSS + FRED, free-first, 1M articles/day.
- **Live-trading gates (D34 + D35 + D36):** no numeric pass/fail thresholds —
  dossiers are information-only.
