# Emporion-Chronos v3 — Universal Trading Platform Architecture

> v3 turns Emporion-Chronos from a copy-trading platform into a **universal
> trading platform**: connectivity to every broker/venue class, data ingestion,
> strategy research lab (no-code + code + webhooks + external runners),
> backtesting, quant research, OMS/EMS execution, AI agents, social/copy
> trading + marketplace, risk guardrails, analytics/journaling, automation,
> notifications and billing.
>
> Every engine lives in its own subfolder under `backend/app/engines/<name>/`
> and is reachable ONLY through the EngineHub (`app.state.engines`) and the
> REST API. Engines talk to each other through the EventBus and the hub —
> never by importing each other's internals.

## 1. Core rules (apply to ALL contributors)

1. **Engine contract** — every engine class:
   - `__init__(self, db, bus, brokers=None, settings_obj=None, hub=None)` (extra kwargs allowed, all optional)
   - class attr `name: str` (unique, lowercase, e.g. `"backtest"`)
   - `async def start(self) -> None`, `async def stop(self) -> None` (idempotent, never raise)
   - `async def run_cycle(self) -> dict | None` (one supervision tick; safe to fail → return `{"error": ...}`)
   - `def status(self) -> dict` (JSON-safe health snapshot: `{"name":..., "state":"running|idle|stopped", ...}`)
2. **DB access** — only via the `Database` DAL (`db.execute(sql, params)->cursor`, `db.query(sql, params)->list[sqlite3.Row]`, `db.get_state/set_state`). Use `?` placeholders. Follow the style of `engines/copying/service.py`.
3. **Events** — `bus.emit(user_id_or_None, "event_type", payload_dict)` for anything other engines/UI should see. Event types use dot notation: `lab.signal`, `backtest.done`, `quant.job_done`, `ai.verdict`, `automation.fired`, `notification.sent`, `bridge.event`, `marketplace.subscribe`.
4. **No engine imports another engine's internals.** Cross-engine calls go through the `hub` reference (e.g. `self.hub.execution`).
5. **Optional heavy deps** (pandas OK to import — it is installed; numpy OK; sklearn OK). Everything else (yfinance, ccxt, vectorbt, qlib, jesse, freqtrade, aiosmtplib, ...) MUST be imported lazily inside functions with try/except ImportError and a documented pure-Python fallback. **All tests must pass with none of them installed.**
6. **Time** — UTC ISO-8601 strings via `datetime.now(timezone.utc).isoformat()` (see `app.database.now`).
7. **Naming** — the app UI never shows the strings `mt5-`, `mt4-` or `mt5-httpapi`. Display names: **MetaTrader 5**, **MetaTrader 4**, **cTrader**, **DXtrade**, **Match-Trader**, **TradeLocker**, **Interactive Brokers**, **Alpaca**, **Tradier**, **Crypto (CEX/DEX)**.
8. **Money** — all amounts are REAL numbers in account currency; revenue figures aggregate `deals.realized_pnl` + engine-computed PnL. Marketplace/billing amounts are all **0.00** during beta (fields exist, values zero).
9. **Tests** — pytest, follow `backend/tests/conftest.py` fixture style (`client` fixture builds the app with a temp DB). New test files: `test_lab.py`, `test_backtest.py`, `test_quant.py`, `test_data.py`, `test_ai.py`, `test_marketplace.py`, `test_analytics_engine.py`, `test_automation.py`, `test_notifications.py`, `test_billing.py`, `test_bridges.py`, `test_adapters.py`, `test_overview.py`.
10. **Python** 3.11+ compatible, stdlib + fastapi + httpx + pydantic only at import time (plus pandas/numpy/sklearn which are installed).

## 2. Engine map (v3)

Existing (v2, unchanged): `copying`, `execution` (OMS+EMS: TWAP, trailing, TP ladders), `strategies` (rule strategies), `monitoring`.

New engines — each a subpackage `backend/app/engines/<name>/`:

| # | subfolder | engine class | `name` | purpose |
|---|-----------|--------------|--------|---------|
| 1 | `lab/` | `LabEngine` (service.py) | `lab` | Strategy Lab: builder + code + webhook + external-runner strategies, paper trading |
| 2 | `backtest/` | `BacktestEngine` (service.py) | `backtest` | vectorized + event-driven backtests, robustness, metrics |
| 3 | `quant/` | `QuantEngine` (service.py) | `quant` | factors, pairs/cointegration, ML hooks, optimizer |
| 4 | `data/` | `DataEngine` (service.py) | `data` | OHLCV/tick ingestion, alt data, sentiment, storage, worldmonitor pull |
| 5 | `ai/` | `AIEngine` (service.py) | `ai` | agent committee, MCP gateway, guardrails |
| 6 | `marketplace/` | `MarketplaceEngine` (service.py) | `marketplace` | listings, subscriptions, leaderboard, verified track records |
| 7 | `analytics/` | `AnalyticsEngine` (service.py) | `analytics` | journal, MFE/MAE, equity curves, reports, correlation |
| 8 | `automation/` | `AutomationEngine` (service.py) | `automation` | no-code trigger rules (guardrails, alerting, circuit breakers) |
| 9 | `notifications/` | `NotificationEngine` (service.py) | `notifications` | email/telegram/discord/webhook router (zeroed config → simulated outbox) |
| 10 | `billing/` | `BillingEngine` (service.py) | `billing` | plans, subscriptions, invoices, usage — all zero |

## 3. Engine specifications

### 3.1 lab/ — Strategy & Research Lab
Files: `service.py`, `builder.py`, `sandbox.py`, `webhooks.py`, `runtime.py`, `importers.py`.
- `LabEngine`: CRUD for `lab_strategies` (kinds: `builder`, `code`, `webhook`, `external`); activation links a strategy to a **paper account** (creates one via paper broker if missing); `run_cycle()` evaluates active builder/code strategies on latest candles from the data engine (`hub.data.latest(symbol, timeframe, limit)`), routes resulting intents through `hub.execution` (paper); persists `lab_signals`.
- `builder.py`: rule DSL — config `{"rules":[{"if":{"left":"rsi_14","op":"<","right":30},"then":{"action":"buy","size_pct":2}}], "exit": {...}}`. Indicators: `sma, ema, rsi, atr, macd, bbands, momentum, stoch` implemented in pure pandas. `evaluate(rules, candles_df) -> list[intent]`.
- `sandbox.py`: `run_code_strategy(code, candles_df, capital)` — exec in restricted namespace (`{"__builtins__": safe_builtins}`), strategy API: function `def strategy(ctx)` returning intents, `ctx` exposes `ctx.candles`, `ctx.indicators`, `ctx.position`, `ctx.buy(size_pct)`, `ctx.sell(...)`, `ctx.close()`. Timeout via `signal.alarm` guard (tests: 2s). Errors → structured result `{"ok": False, "error": ...}`.
- `webhooks.py`: `ingest(payload, secret)` — validates `{"secret":..., "symbol","side","price","size","type"}`; TradingView alert compat (`{"passphrase":...}` also accepted); creates signal + order intent. Public method used by API router.
- `runtime.py`: Strategy Runtime Protocol (SRP) — external runners (C++/Rust/any) register as `srp_runners` rows with `endpoint_url`; evaluation POSTs `{"candles":[...], "position":..., "account":...}` to `endpoint_url/evaluate`, expects `{"action":"buy|sell|close|hold","size_pct":...,"reason":...}`; graceful timeout/failure → signal skipped with status `runner_error`.
- `importers.py`: `import_ea(text)` / `import_pine(text)` — best-effort static parse (extract symbol, lot, SL/TP, indicator calls) → returns a builder-config draft + `"needs_review": True`.

### 3.2 backtest/ — Test Before You Trade
Files: `service.py`, `vectorized.py`, `eventdrive.py`, `robustness.py`, `metrics.py`.
- `BacktestEngine.run(run_id)`: loads `backtests` row, fetches candles (data engine, fallback synthetic), dispatches by `config.engine` = `vectorized|event_driven`, stores metrics + equity curve + trades + log, emits `backtest.done`. Runs inline (async) — a run must finish < 10s on 2k bars in tests.
- `vectorized.py`: pure pandas/numpy vectorized sweep (vectorbt-inspired, no vectorbt import required; if vectorbt IS installed may use it, but must work without). Input: candles df, param grid, strategy spec (builder rules or `cross(fast, slow)` style spec). Output: per-combo metrics; best combo highlighted.
- `eventdrive.py`: bar-by-bar simulation: market/limit orders, partial fills (fill_ratio by volume), spread, commission per side, slippage bps, latency bars (signal→fill delay), SL/TP/bracket/trailing emulation. Positions tracked with avg price; supports `close_partial`.
- `robustness.py`: `walk_forward(params, segments)`, `monte_carlo(trades, n=1000)` (bootstrap trade order, return percentiles), `out_of_sample(split)`, `overfit_score(in_sample, oos)` (deflated-ish heuristic 0..1).
- `metrics.py`: `total_return, cagr, sharpe, sortino, max_drawdown, calmar, profit_factor, win_rate, expectancy, exposure, trades_count, avg_trade, best_trade, worst_trade, recovery_factor` — all from equity curve + trade list (pure python/numpy).

### 3.3 quant/ — Quant Research
Files: `service.py`, `factors.py`, `statslib.py`, `ml.py`, `optimizer.py`.
- `QuantEngine`: `quant_jobs` CRUD; `run(job)` executes by kind: `factors|pairs|ml|optimize`; emits `quant.job_done`.
- `factors.py`: momentum (3/6/12), mean-reversion (5d zscore), volatility (20d std), volume (20d ratio), seasonal (dow/month); `factor_ic(returns_matrix, factor_matrix)` (rank IC + t-stat), `factor_returns` (quantile portfolio returns).
- `statslib.py`: `zscore`, `half_life` (OU AR1), `cointegration_test(y, x)` (Engle-Granger manual: OLS residuals + ADF statistic approximation via residual variance ratio — document as approximation), `pairs_signals(spread, window)` → entry/exit z-score bands; `hurst_exponent` (R/S simplified).
- `ml.py`: `train_predict(job)` — features from factors, labels = forward returns sign; sklearn `GradientBoostingClassifier`/`LogisticRegression` if sklearn present (it is), walk-forward split, reports accuracy/precision/recall/AUC-ish (ROCArea via sklearn if available else skip), feature importances. No torch.
- `optimizer.py`: `optimize(strategy_spec, grid, candles, objective="sharpe")` — grid + random search (n_iter) using the backtest engine's vectorized core; returns sorted results.

### 3.4 data/ — Data Ingestion & Storage
Files: `service.py`, `feeds.py`, `altdata.py`, `sentiment.py`, `storage.py`, `worldmonitor.py`.
- `DataEngine`: `ensure_candles(symbol, timeframe, start, end, source)` → fills cache via feeds (yfinance optional; ccxt optional; **synthetic generator fallback** so everything works offline); `latest(symbol, timeframe, limit)` → list[dict] candles (ascending); `symbols()` → known symbol catalog; symbol normalization: `canonical("BTC/USDT","binance")→"BTCUSD"`, `canonical("BTCUSDT")→"BTCUSD"`, `canonical("XBTUSD")→"BTCUSD"`, `canonical("EURUSD.m")→"EURUSD"` (strip broker suffixes `.m`, `-ecn`, `#`, `micro`, `pro`). Inverse `broker_symbol(canonical, platform)` for MT4/MT5 suffix mapping.
- `feeds.py`: `fetch_yfinance`, `fetch_ccxt`, `fetch_worldmonitor`, `synthetic(symbol, timeframe, n, seed)` — deterministic random-walk with regime shifts (seeded per symbol so tests are reproducible).
- `altdata.py`: econ calendar + earnings + news from `app/data/calendar.json` + `app/data/news.json` (existing files) with `next_events(hours)`; on-chain placeholders returning `{"available": False}`.
- `sentiment.py`: `fear_greed()` — proxy score 0..100 computed from synthetic/market data (volatility + momentum blend) with source labels; `news_sentiment(symbol)` — lexicon scorer over news titles (+1/-1 word lists); `combined_sentiment()` → market + per-asset; persists `sentiment_snapshots`.
- `storage.py`: candles upsert (INSERT OR REPLACE), range queries, `to_frame(symbol, timeframe)` → pandas DataFrame, `export_csv` string.
- `worldmonitor.py`: `pull(filters)` — httpx GET to `settings.monitor_api_url` + `/api/...` when configured; timeout 2s; on failure returns `{"available": False, "reason": "worldmonitor not configured"}`; also `status()`.

### 3.5 ai/ — AI & Autonomous Agents
Files: `service.py`, `agents.py`, `mcp.py`, `guardrails.py`.
- `AIEngine.run_committee(topic, context)` — 5 analyst agents (fundamental, technical, sentiment, quant, risk) each produce `{"stance":"bullish|bearish|neutral","confidence":0..1,"thesis":"...","key_points":[...]}` from context (candles, sentiment, positions). 2 debate rounds (agents see each other's round-1 stances and may adjust). Verdict: weighted vote + risk agent veto power. Persist `ai_committee_runs`, emit `ai.verdict`. **Deterministic heuristics** (indicators + sentiment inputs) — an optional LLM hook `settings.ai_llm_endpoint` (empty default → heuristics).
- `agents.py`: agent registry with `describe()` for the UI; each agent = pure function `(context) -> opinion`.
- `mcp.py`: MCP tool gateway — `tools_manifest()` returns JSON manifest (name, description, input schema) for tools: `list_accounts, get_portfolio, read_market, run_backtest, place_paper_order, list_strategies, get_risk_state, send_alert`. Tools execute against the hub. Served at `/api/v1/ai/mcp` so Claude/Cursor/external agents can consume. Document the connect flow (works with alpaca-mcp, jesse MCP, gs-quant MCP as peers — see adapters).
- `guardrails.py`: `Guardrails` — hard caps agents/automations cannot override: `max_order_size`, `max_daily_trades`, `symbol_whitelist`, `live_requires_approval` (default True). `check(intent, account_state) -> (ok, reasons)`. Enforced inside `AIEngine` before any paper order and exposed via API.

### 3.6 marketplace/ — Social & Marketplace
Files: `service.py`, `leaderboard.py`.
- `MarketplaceEngine`: listings CRUD (kind: `strategy|signals|copier|agent`, price_monthly REAL default 0.0), subscribe/cancel (`marketplace_subs`), verification: `verify(listing_id)` computes stats from analytics engine (win rate, sharpe, max dd, months tracked) and sets `verified` + `stats`; revenue is **always 0.00** (beta) but tracked in `stats.revenue`.
- `leaderboard.py`: `rank(scope)` — risk-adjusted: sort by `sharpe`, expose `sortino, max_dd, profit_factor, roi, months, verified`; `entries()` include copier leaders + strategy listings.

### 3.7 analytics/ — Journaling & Platform Ops
Files: `service.py`, `journal.py`, `equity.py`, `reports.py`.
- `AnalyticsEngine`: `sync_journal()` — builds `journal_entries` from deals (mirror of closed trades): MFE/MAE from candle extremes since entry (data engine candles; fallback `None`), R-multiple = pnl / initial risk; `equity_curve(user)` — aggregated from deals + equity snapshots; `drawdown_series`; `reports(period)` — daily/weekly aggregates per category (copier/strategies/lab/backtest-paper), `strategy_correlation` (pearson of daily returns between strategies, numpy); `overview_stats()` — THE function the overview API consumes: `{total_revenue, total_pnl, win_rate, sharpe, max_dd, by_category:{copier:{pnl,trades,active}, strategies:{...}, lab:{...}, marketplace:{revenue:0,...}, ...}, equity_curve:[...], alerts:[...]}`.
- `journal.py`: entry CRUD + tags/notes.
- `equity.py`: curve math (pure numpy).
- `reports.py`: period grouping helpers.

### 3.8 automation/ — No-Code Triggers
Files: `service.py`, `rules.py`.
- `AutomationEngine`: rules CRUD (`automation_rules`), `run_cycle()` evaluates enabled rules against account/engine state + recent events; firing → executes actions, records `automation_runs`, emits `automation.fired` + sends notification via hub (notifications engine) — all with `contextlib.suppress`.
- `rules.py`: trigger DSL — `{"when":{"metric":"daily_drawdown_pct","op":">","value":3}, "actions":[{"type":"close_all"},{"type":"pause_copier","copier_id":"..."},{"type":"set_kill_switch","value":true},{"type":"notify","subject":"...","body":"..."},{"type":"pause_engine","engine":"strategies"}]}`. Metrics available: `daily_drawdown_pct, daily_pnl, open_positions, equity, engine_status, time_utc_hhmm, news_window (bool)`. Cooldown: rule-level `cooldown_sec` default 300.

### 3.9 notifications/ — Alerts (zeroed)
Files: `service.py`, `channels/__init__.py`, `channels/email.py`, `channels/telegram.py`, `channels/discord.py`, `channels/webhook.py`.
- `NotificationEngine`: channel CRUD (`notification_channels`, config JSON with EMPTY defaults), `send(user_id, subject, body, channels=None)` — routes to enabled channels; with empty config the message is stored in `notification_outbox` with status `not_configured` (never crashes, never blocks); real senders (aiosmtplib SMTP, Telegram Bot API via httpx, Discord webhook, generic webhook) implemented but inert until config provided. Templates: `trade_filled, drawdown_alert, engine_down, daily_report`.
- All demo seed channels have empty credentials → UI shows "Not configured — simulated".

### 3.10 billing/ — Billing (all zero)
Files: `service.py`.
- `BillingEngine`: plans seeded: `free` ($0), `pro` ($0 — "beta"), `enterprise` ($0 — "beta") with limits JSON (`{max_accounts, max_copiers, max_strategies, api_rpm}`); subscription management; `invoice(user, period)` → always amount 0.00 with line items; usage metering (`billing_usage` counters: api_calls, backtest_runs, copier_trades); `summary()` for settings page. No payment provider integration (placeholders documented).

## 4. Bridges — Chronos Bridge (own MT4/MT5 implementation)

Folder: `backend/app/bridges/`. Transport: **localhost HTTP+JSON polling** (MQL `WebRequest` can only do client→server, so OUR backend is the HTTP server and the EA polls) — improved from DWX ZMQ + mt5-httpapi designs.

Files:
- `common/__init__.py`, `common/protocol.py` — shared models: `BridgeCommand {id, request_id, action: OPEN|MODIFY|CLOSE|CLOSE_PARTIAL|CLOSE_ALL|SYNC|PING, symbol, side, order_type: market|limit|stop, price, sl, tp (ABSOLUTE prices), volume, ticket, close_volume, comment, client_order_id, expires_at}`; `BridgeEvent {type: account|positions|orders|deals|order_update, ...}`; `HelloRequest {platform, account_login, broker, currency, leverage, symbols[], timezone_utc_offset, terminal_build}`; auth via `X-Chronos-Token` header checked against `settings.bridge_token` (if empty → localhost only).
- `server.py` — `create_bridge_server(db, bus, platform)` returns an `APIRouter` (mounted at `/bridges/{platform}/v1` by main app; also runnable standalone: `python -m app.bridges.server`): 
  - `POST /hello` (EA announces; server creates/updates terminal session, returns `{ok, poll_interval_ms, server_time}`)
  - `POST /poll` (EA long-poll: returns pending `bridge_commands` for this terminal; marks them `sent`)
  - `POST /ack` (EA posts command results `{request_id, ok, ticket?, retcode?, detail?}` → stored, mapped to `bridge_commands.result`; server emits `bridge.event`)
  - `POST /events` (EA pushes account/positions/deals snapshots + `order_update` events incl. partial closes; server upserts mirror tables and emits events)
  - `GET /health` (bridge liveness for monitoring engine)
  - Terminal sessions kept in `bridge_terminals` table (platform, account_ref, last_seen, meta JSON).
- `mt5/client.py` — `ChronosMT5Client(BrokerAdapter)` — implements the SAME BrokerAdapter interface as `brokers/mt5.py` but talks to the bridge server directly in-process (calls the server's internal queue, not HTTP loopback): enqueue command → wait ack (timeout) → refresh mirror. Supports `place_order, close_position, close_position_partial, modify_position, cancel_pending_order, get_account, list_positions, list_pending_orders, get_history_deals, test_connection`. Dedup: `client_order_id` ring buffer rejects duplicates. Platform display label: `"MetaTrader 5"`.
- `mt4/client.py` — same for MT4 (`"MetaTrader 4"`); MT4 differences: no hedging account nuance handling needed (netting assumption documented), volume in lots, positions identified by ticket.
- `mt5/ea/EmporionChronos.mq5` — full MQL5 EA (compilable): inputs `InpBridgeUrl` (default `http://localhost:8000/bridges/mt5/v1`), `InpToken`, `InpPollMs=250`; `OnTimer` → poll+execute loop; executes OPEN/MODIFY/CLOSE/CLOSE_PARTIAL (with `PositionClosePartial`) /CLOSE_ALL/SYNC; posts events with UTC timestamps (`TimeGMT`), broker-symbol suffix mapping input `InpSymbolSuffix`; reconnect/backoff on WebRequest errors; logs to journal.
- `mt4/ea/EmporionChronos.mq4` — MQL4 equivalent (uses `OrderSend/OrderClose/OrderModify`, `OrderClose` partial via lots param).
- `mt5/simulator.py`, `mt4/simulator.py` — `TerminalSimulator` class: fake terminal with equity/positions/deals, deterministic fills (price + slippage bps), partial close support, ticked by tests; used in `test_bridges.py` to prove end-to-end: place → partial close → close → positions synced.

Known mt5-httpapi bugs fixed (document in `bridges/README.md`): retry storms, non-JSON error bodies, client_order_id charset, DONE_PARTIAL double-close, broker-local timestamps, no dedup, no event push (we have `/events`).

## 5. Adapters — third-party repo integrations

Folder `backend/app/adapters/`. One registry + per-repo integration modules. **Every adapter degrades gracefully when the tool is not installed.**

- `registry.py` — `AdapterSpec` dataclass: `id, title, repo, category (data|backtest|quant|execution|ai|bridge|platform), integration (python-lib|cli-subprocess|http-service|mcp|concepts), status (built_in|optional|sidecar|documented), capabilities[], install (str), config_schema (dict), notes`; `all_adapters() -> list[AdapterSpec]`; `get(adapter_id)`.
- Functional now: `yfinance_feed.py` (data; optional import), `ccxt_bridge.py` (data + execution; optional import; paper/sandbox flag), `vectorbt_runner.py` (backtest; optional), `talib_indicators.py` (indicators via `ta`/`pandas_ta` pip name `pandas-ta` optional), `sklearn_models.py` (ML — sklearn IS installed), `alpaca_client.py` (optional alpaca-py), `freqtrade_runner.py` (CLI subprocess if `freqtrade` binary exists), `jesse_runner.py` (CLI if installed), `openbb_client.py` (HTTP to configured OpenBB server), `hummingbot_client.py` (HTTP to hummingbot instance), `lean_client.py` (CLI `lean` if installed), `qlib_runner.py` (optional import), `arcticdb_store.py` (optional import), `ib_insync_client.py` (optional import), `gsquant_examples.py` (documented patterns), `kronos_notes.py` (documented: K-line foundation model integration plan), `tradingagents_adapter.py` (documented: TS repo, connect via subprocess), `ai_hedge_fund_adapter.py` (documented), `rd_agent_adapter.py` (documented), `vibe_trading_adapter.py` (documented MCP), `prosperity_notes.py` (documented), `agent_skills_adapter.py` (SKILL.md import for AI engine persona), `dwx_compat.py` (documented migration path from DWX ZMQ bridge), `vnpy_notes.py`, `backtrader_runner.py` (CLI subprocess), `zipline_notes.py`, `stocksharp_notes.py` (C# sidecar), `octobot_notes.py`, `gocryptotrader_notes.py`, `quickfix_notes.py` (FIX gateway plan).
- `mcp_catalog.py` — MCP servers manifest (ours + alpaca-mcp-server, jesse, gs-quant, Vibe-Trading, metatrader-mcp) with endpoints/usage.

## 6. Brokers — registry extension (v3)

New files in `backend/app/brokers/` (same BrokerAdapter interface):
- `ctrader.py` — cTrader Open API (documented gRPC/protobuf + REST bridge plan; implements interface with `BrokerError("cTrader Open API requires OAuth setup")` for live calls, but full config schema + test connection flow)
- `dxtrade.py` — DXtrade REST (basic REST client, paper-safe defaults)
- `ibkr.py` — IBKR via ib_insync optional + Client Portal webhook notes
- `alpaca.py` — Alpaca via alpaca-py optional + REST fallback
- `tradier.py` — Tradier REST schema
- `crypto.py` — CEX/DEX via ccxt optional (Binance/Bybit/OKX/Coinbase/Kraken/Hyperliquid where supported), sandbox flag
All registered in `brokers/__init__.py build_registry()` with display names (rule 7).

## 7. Database v3 — `backend/db/`

`schema.sql` + `migrations/003_v3_universal_platform.sql` (both maintained; database.py auto-applies schema.sql on fresh DB, migration runner `db/migrate.py` applies numbered migrations for existing DBs — `python -m db.migrate` from backend/). New tables: see migration file (authoritative DDL): `lab_strategies, lab_signals, srp_runners, backtests, quant_jobs, marketplace_listings, marketplace_subs, notification_channels, notification_outbox, billing_plans, billing_subscriptions, billing_invoices, billing_usage, automation_rules, automation_runs, ai_committee_runs, candles, sentiment_snapshots, bridge_terminals, bridge_commands, bridge_events, journal_entries`. All with TEXT pk (uuid), TEXT timestamps, REAL money.

## 8. API v3 (new routers under `/api/v1`)

Pattern: follow `app/api/analytics.py` (read it first): `router = APIRouter(prefix="/api/v1/<x>", tags=["<x>"])`, `get_user` dep for auth, JSON-safe responses.

| router file | endpoints |
|---|---|
| `overview.py` | `GET /api/v1/overview` (aggregate: total revenue, by-category analysis, equity curve, alerts, engines status), `GET /api/v1/overview/categories` |
| `lab.py` | CRUD `/lab/strategies`, `POST /lab/strategies/{id}/activate|deactivate|test`, `POST /lab/webhook` (public, secret auth), `GET /lab/signals`, CRUD `/lab/runners`, `POST /lab/import/ea|pine` |
| `backtests.py` | CRUD `/backtests`, `POST /backtests/{id}/run`, `GET /backtests/{id}/result`, `GET /backtests/{id}/trades` |
| `quant.py` | CRUD `/quant/jobs`, `POST /quant/jobs/{id}/run`, `GET /quant/factors/catalog`, `POST /quant/pairs/analyze` |
| `ai.py` | `POST /ai/committee/run`, `GET /ai/agents`, `GET /ai/mcp` (tools manifest), `POST /ai/mcp/tools/{tool}/invoke`, `GET /ai/guardrails`, `PUT /ai/guardrails` |
| `marketplace.py` | CRUD `/marketplace/listings`, `POST /marketplace/listings/{id}/subscribe|unsubscribe|verify`, `GET /marketplace/leaderboard`, `GET /marketplace/subscriptions` |
| `notifications.py` | CRUD `/notifications/channels`, `POST /notifications/test`, `GET /notifications/outbox` |
| `billing.py` | `GET /billing/plans`, `GET /billing/subscription`, `POST /billing/subscribe`, `GET /billing/invoices`, `GET /billing/usage` |
| `automation.py` | CRUD `/automation/rules`, `POST /automation/rules/{id}/test`, `GET /automation/runs` |
| `integrations.py` | `GET /integrations` (adapters registry), `GET /integrations/{id}`, `GET /integrations/mcp-catalog`, `GET /integrations/worldmonitor` |
| `bridges_api.py` | `GET /bridges/status`, `GET /bridges/terminals` (admin) — NOTE: the EA-facing bridge endpoints live on the main app under `/bridges/{mt5|mt4}/v1/*` (see §4) |
| `market.py` (extend existing) | add `GET /market/sentiment` (fear&greed + news + combined), `GET /market/sentiment/history` — implemented by data engine |

`app/api/__init__.py` registers ALL routers (pre-wired by architect). Bridge routers mounted in `main.py` via `app.include_router(bridge_router_mt5)` etc. (pre-wired).

## 9. Frontend v3 (Next.js app router, shadcn/ui + lucide-react + recharts)

Data access: same pattern as existing pages — fetch via `/api/proxy/...` (see `MarketView.tsx`) or server components; dark zinc theme; `StatCard`, `PctBadge`, `StatusBadge` from `components/emporion/bits.tsx`; charts via `recharts`.

Routes (page.tsx + view component in `components/emporion/`):
- `/dashboard` — **Overview v2**: hero stats (Total revenue, Total PnL, Win rate, Sharpe, Max DD, Active engines), equity curve chart, per-category cards (Copier, Strategies/Lab, Backtests, Quant, AI, Marketplace, Risk, Monitoring) each with mini-stats + link, alerts feed, engine status strip. Data: `GET /api/v1/overview`.
- `/dashboard/strategies` — **Strategy Lab** (rebuild existing page): tabs Builder (visual rule editor → builder DSL JSON), Code (editor textarea + test run), Signals (webhook URL + secret + recent signals), Runners (SRP endpoints), Paper results. 
- `/dashboard/backtests` — list + new run dialog (strategy, symbol, timeframe, engine type, costs config), run detail: metrics grid, equity curve, drawdown, trades table, robustness (Monte Carlo percentiles, walk-forward table).
- `/dashboard/quant` — jobs list, factor analysis form (symbol, factors → IC table/charts), pairs analyzer (two symbols → spread/z-score/half-life chart + signals), ML quick train, optimizer results.
- `/dashboard/risk` — guardrails (AI hard caps editor), kill switch, pre-trade rules, position sizers (fixed-fractional/Kelly/ATR calculator), daily drawdown state.
- `/dashboard/analytics` — journal table (tags, MFE/MAE, R), equity + drawdown charts, per-strategy correlation matrix heatmap, period reports.
- `/dashboard/marketplace` — browse listings (cards, verified badge), leaderboard table (risk-adjusted), my subscriptions, create listing.
- `/dashboard/agents` — committee runner (topic + context → analyst cards with stances/confidence, debate rounds, verdict), MCP tools manifest + connect instructions, guardrails summary.
- `/dashboard/automations` — rules list, trigger builder (metric/op/value + actions multi-select), runs history.
- `/dashboard/settings` — tabs: Connections (broker accounts + adapters status), Notifications (channels CRUD, all "Not configured — simulated", outbox), Billing (plans all $0, invoices $0, usage), Bridge setup (EA download links, token, instructions; display "MetaTrader 5 / MetaTrader 4", never "mt5-").
- `/dashboard/market` — add **Sentiment** tab/section (fear&greed gauge, news sentiment list, combined score) alongside existing quotes.
- Nav sections: Overview; Trading (Copier, Accounts, Groups, Trade); Research (Strategies, Backtests, Quant, Agents); Intelligence (Market, Monitoring); Manage (Risk, Analytics, Automations, Marketplace, Settings; Admin if role=admin).
- Landing `/` — keep structure, refresh copy: "Universal trading platform" pillars (Connect, Research, Test, Automate, Copy, Monitor), CTA → `/dashboard`.

## 10. Config additions (`app/config.py`, env `EMPORION_*`)

```
bridge_token: str = ""                     # Chronos Bridge auth (empty = localhost dev)
bridge_poll_ms: int = 250
lab_paper_capital: float = 100000.0
ai_llm_endpoint: str = ""                  # optional LLM hook (heuristic fallback)
notifications_smtp: str = ""               # zeroed
notifications_telegram_token: str = ""     # zeroed
notifications_discord_webhook: str = ""    # zeroed
openbb_url: str = ""                       # optional sidecar
hummingbot_url: str = ""                   # optional sidecar
```
(Pre-wired by architect; engines read via `self.settings`.)

## 11. Docker / no-Docker

- **Docker (recommended)**: `docker compose up --build` starts backend (8000), frontend (3000), worldmonitor stack. One command, no dev servers.
- **No Docker**: `cd backend && pip install -r requirements.txt && ./run.sh` + `cd frontend && npm install && npm run build && npm start`. Both documented in README.
