# Emporion-Chronos v3 — Build Roadmap (130 tasks)

Legend: [x] done · [ ] todo · owner: ARCH=architect, BE-n=backend agent n, FE-n=frontend agent n

## Phase 0 — Foundation (ARCH)
1. [x] Recover repo from GitHub, verify baseline (110 tests green)
2. [x] Pull 43 reference repos (20 user-listed + 23 discovered) into reference/
3. [x] Integration matrix: /home/z/my-project/reference/INTEGRATION-MATRIX.md
4. [x] docs/ARCHITECTURE-V3.md — contracts for all engines/bridges/adapters/API/UI
5. [x] Pre-wire EngineHub with all 10 new engines
6. [x] Pre-wire API registry with all 11 new routers + bridge routers
7. [x] Config v3 additions (bridge, lab, ai, notifications, sidecars)
8. [x] DB migration 003 + schema.sql v3 (22 new tables) + db/migrate.py runner
9. [x] Frontend nav pre-wire (5 sections, 16 entries)

## Phase 1 — Backend engines (BE-1: lab/backtest/quant)
10. [x] engines/lab/service.py — LabEngine skeleton + CRUD
11. [x] engines/lab/builder.py — indicator library (sma/ema/rsi/atr/macd/bbands/stoch/momentum)
12. [x] engines/lab/builder.py — rule DSL evaluate() → intents
13. [x] engines/lab/sandbox.py — restricted exec, ctx API, timeout
14. [x] engines/lab/webhooks.py — TradingView/signal ingest + secret auth
15. [x] engines/lab/runtime.py — SRP external runners (HTTP evaluate)
16. [x] engines/lab/importers.py — EA + Pine best-effort import
17. [x] engines/lab/service.py — paper trading loop via hub.execution, lab_signals
18. [x] tests/test_lab.py — builder, sandbox, webhook, runner, importer (10+ tests)
19. [x] engines/backtest/metrics.py — 15+ metrics
20. [x] engines/backtest/eventdrive.py — bar-by-bar sim, partial fills, spread/commission/slippage/latency
21. [x] engines/backtest/eventdrive.py — SL/TP/bracket/trailing emulation + close_partial
22. [x] engines/backtest/vectorized.py — pandas sweep + param grid
23. [x] engines/backtest/robustness.py — walk-forward, Monte Carlo, OOS, overfit score
24. [x] engines/backtest/service.py — run lifecycle, persistence, events
25. [x] tests/test_backtest.py — metrics math, sim correctness, MC determinism (12+ tests)
26. [x] engines/quant/factors.py — 5 factor families + rank IC + quantile returns
27. [x] engines/quant/statslib.py — zscore, half-life, cointegration approx, pairs signals, hurst
28. [x] engines/quant/ml.py — sklearn walk-forward classifier + report
29. [x] engines/quant/optimizer.py — grid + random search on backtest core
30. [x] engines/quant/service.py — job lifecycle
31. [x] tests/test_quant.py — factors, cointegration on synthetic pair, ML, optimizer (12+ tests)

## Phase 2 — Backend engines (BE-2: data/ai/marketplace/analytics/automation)
32. [x] engines/data/storage.py — candles upsert/query/to_frame/export
33. [x] engines/data/feeds.py — yfinance/ccxt optional + deterministic synthetic fallback
34. [x] engines/data/service.py — ensure_candles/latest + symbol canonicalization/suffix mapping
35. [x] engines/data/altdata.py — econ calendar, earnings, news, next_events
36. [x] engines/data/sentiment.py — fear&greed proxy, lexicon news sentiment, combined
37. [x] engines/data/worldmonitor.py — configured pull + graceful unavailability
38. [x] tests/test_data.py — canonicalization, synthetic determinism, storage roundtrip, sentiment bounds (12+ tests)
39. [x] engines/ai/agents.py — 5 analysts (deterministic heuristics) + registry
40. [x] engines/ai/service.py — committee run, 2 debate rounds, risk veto, persistence, LLM hook stub
41. [x] engines/ai/guardrails.py — hard caps + check()
42. [x] engines/ai/mcp.py — tools manifest + invoke against hub
43. [x] tests/test_ai.py — committee verdict, veto, guardrails, MCP manifest (10+ tests)
44. [x] engines/marketplace/service.py — listings/subs/verify (revenue always 0)
45. [x] engines/marketplace/leaderboard.py — risk-adjusted ranking
46. [x] tests/test_marketplace.py — CRUD, subscribe, verify, leaderboard order (8+ tests)
47. [x] engines/analytics/journal.py — entries + tags/notes
48. [x] engines/analytics/equity.py — curves + drawdown
49. [x] engines/analytics/reports.py — period aggregation, correlation matrix
50. [x] engines/analytics/service.py — sync_journal, MFE/MAE, R-multiple, overview_stats()
51. [x] tests/test_analytics_engine.py — journal sync, MFE/MAE calc, overview shape (10+ tests)
52. [x] engines/automation/rules.py — trigger DSL + metric evaluation
53. [x] engines/automation/service.py — rules CRUD, cycle evaluation, cooldowns, action exec
54. [x] tests/test_automation.py — drawdown trigger fires close_all + notify, cooldown (8+ tests)

## Phase 3 — Backend engines (BE-3: notifications/billing/bridges)
55. [x] engines/notifications/channels/email.py — SMTP sender (inert when unconfigured)
56. [x] engines/notifications/channels/telegram.py — Bot API sender (inert when unconfigured)
57. [x] engines/notifications/channels/discord.py + webhook.py — senders (inert when unconfigured)
58. [x] engines/notifications/service.py — channel CRUD, router, outbox, templates
59. [x] tests/test_notifications.py — CRUD, zeroed config → not_configured status, outbox (8+ tests)
60. [x] engines/billing/service.py — plans/subscriptions/invoices/usage all zero
61. [x] tests/test_billing.py — plans seeded, invoice 0.00, usage counters (6+ tests)
62. [x] bridges/common/protocol.py — command/event models + token auth helper
63. [x] bridges/server.py — hello/poll/ack/events/health endpoints, terminal sessions
64. [x] bridges/mt5/client.py — BrokerAdapter via bridge queue (dedup, partial close)
65. [x] bridges/mt4/client.py — MT4 variant
66. [x] bridges/mt5/ea/EmporionChronos.mq5 — full EA (poll loop, all actions, UTC, suffix map, backoff)
67. [x] bridges/mt4/ea/EmporionChronos.mq4 — MQL4 EA
68. [x] bridges/mt5/simulator.py + mt4/simulator.py — deterministic terminal simulators
69. [x] bridges/README.md — protocol doc + fixed-bugs list
70. [x] tests/test_bridges.py — end-to-end: hello→place→partial close→close→sync, dedup, auth (14+ tests)

## Phase 4 — Brokers, adapters, API (BE-4)
71. [x] brokers/ctrader.py + dxtrade.py + tradier.py — interface + config schemas
72. [x] brokers/ibkr.py + alpaca.py — optional-lib clients with REST fallback
73. [x] brokers/crypto.py — ccxt optional bridge (sandbox flag)
74. [x] brokers/__init__.py — register all with display names
75. [x] adapters/registry.py — AdapterSpec + catalog (30+ entries)
76. [x] adapters/yfinance_feed.py, ccxt_bridge.py, vectorbt_runner.py, talib_indicators.py (functional-optional)
77. [x] adapters/sklearn_models.py, alpaca_client.py, freqtrade_runner.py, jesse_runner.py
78. [x] adapters/openbb_client.py, hummingbot_client.py, lean_client.py, qlib_runner.py
79. [x] adapters/arcticdb_store.py, ib_insync_client.py, backtrader_runner.py
80. [x] adapters/*_notes.py — documented integrations (gs-quant, Kronos, TradingAgents, ai-hedge-fund, RD-Agent, Vibe-Trading, prosperity, agent_skills, dwx, vnpy, zipline, StockSharp, OctoBot, gocryptotrader, quickfix, FinRL/tensortrade/FinGPT)
81. [x] adapters/mcp_catalog.py — MCP manifest
82. [x] api/overview.py — aggregate endpoint (consumes analytics.overview_stats + hub)
83. [x] api/lab.py, api/backtests.py, api/quant.py — routers
84. [x] api/ai.py (committee, agents, MCP, guardrails)
85. [x] api/marketplace.py, api/notifications.py, api/billing.py, api/automation.py
86. [x] api/integrations.py, api/bridges_api.py
87. [x] api/market.py — add sentiment endpoints
88. [x] app/seed.py — extend: demo lab strategy, backtest, quant job, listings, channels (zeroed), plans, automation rule
89. [x] requirements.txt — document optional extras (no hard deps added)
90. [x] tests/test_adapters.py — registry completeness, graceful degradation (10+ tests)
91. [x] tests/test_overview.py + tests/test_api_v3.py — new endpoints contract (15+ tests)

## Phase 5 — Frontend (FE-1: overview/lab/backtests/quant)
92. [x] lib: overview types + fetchers
93. [x] dashboard/page.tsx — Overview v2 (hero stats, equity curve, category cards, alerts, engines strip)
94. [x] components/emporion/OverviewView.tsx rebuild
95. [x] dashboard/strategies/page.tsx — Strategy Lab (tabs: Builder/Code/Signals/Runners/Paper)
96. [x] components/emporion/LabView.tsx — rule editor, code editor + test, webhook URL display
97. [x] dashboard/backtests/page.tsx + BacktestsView.tsx — runs list, new-run dialog, detail (metrics grid, equity, drawdown, trades, robustness)
98. [x] dashboard/quant/page.tsx + QuantView.tsx — jobs, factors, pairs, ML, optimizer tabs
99. [x] shared: MetricGrid, EquityChart, DrawdownChart, TradesTable, JsonEditor components

## Phase 6 — Frontend (FE-2: risk/analytics/marketplace/agents/automations/settings)
100. [x] dashboard/risk/page.tsx + RiskView.tsx — guardrails editor, kill switch, sizers, drawdown state
101. [x] dashboard/analytics/page.tsx + AnalyticsView.tsx — journal, equity/dd charts, correlation heatmap, reports
102. [x] dashboard/marketplace/page.tsx + MarketplaceView.tsx — listings, leaderboard, subscriptions
103. [x] dashboard/agents/page.tsx + AgentsView.tsx — committee runner + verdict cards, MCP manifest, guardrails
104. [x] dashboard/automations/page.tsx + AutomationsView.tsx — rule builder + runs history
105. [x] dashboard/settings/page.tsx + SettingsView.tsx — Connections/Notifications/Billing/Bridge tabs (all zero, "MetaTrader 5/4" naming only)

## Phase 7 — Frontend (FE-3: market+sentiment, nav, landing)
106. [x] dashboard/market — Sentiment tab (fear&greed gauge, news sentiment, combined)
107. [x] Nav sections polish (grouped, lucide icons, active states)
108. [x] Landing refresh (universal platform copy, 6 pillars, CTA)
109. [x] Global UI pass: loading states, empty states, error toasts, skeletons
110. [x] Remove any "mt5-" strings from UI surfaces (grep-verified)

## Phase 8 — Integration & ship (ARCH)
111. [x] Resolve import mismatches across agents, wire engine hub fully
112. [x] Full backend suite green (110 old + ~150 new tests)
113. [x] npm install + next build green
114. [x] Smoke: uvicorn boot, all routes respond, engines start, overview returns data
115. [x] docker-compose review (backend, frontend, worldmonitor stack) + env examples
115. [x] README v3 (architecture, quickstart Docker + no-Docker, engine map, integrations table)
116. [x] docs/integrations/<repo>.md for all reference repos
117. [x] db/ verification: schema + migrations + migrate runner committed
118. [x] git add/commit/push to GitHub (PAT), verify tree on remote
119. [x] Final report to user + rotate-token advice

## Deferred / documented-not-built (post-beta backlog)
120. [ ] Real FIX gateway (QuickFIX integration) — documented
121. [ ] DEX wallet signing (Hyperliquid/dYdX/Uniswap) — documented
122. [ ] Real payment provider for billing — placeholders at zero
123. [ ] Live LLM committee (ai_llm_endpoint hook) — heuristic default
124. [ ] PAMM/MAM allocation module — copier covers basic; documented
125. [ ] Tick-level L2/L3 DOM storage — candles first, schema documented
126. [ ] Strategy IP protection (server-side rented strategies) — marketplace documented
127. [ ] Native mobile app — responsive web first
128. [ ] Multi-region latency-optimized routing — SOR single-venue first
129. [ ] Kronos foundation-model inference service — adapter documented
130. [ ] ArcticDB tick store swap — adapter documented
