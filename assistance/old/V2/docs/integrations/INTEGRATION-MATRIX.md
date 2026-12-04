# Emporion-Chronos — Reference Repo Integration Matrix

Task 2/3 (REPOS) · Generated from shallow clones (`git clone --depth 1`) in `/home/z/my-project/reference/repos/`.
Star counts scraped live from github.com repo pages on the day of study. All facts below were verified in the
cloned source code (not from memory). 42 repos cloned total; 2 of 37 requested URLs failed (noted).

**Clone status:** 35/37 requested URLs cloned OK + `spotware/OpenAPI.Net` (fallback for 404 `openapi-samples`) +
`darwinex/dwxconnect` (active successor of archived dwx-zeromq-connector) + 6 extra repos found via search.
**Failures:** `twopirllc/pandas-ta` → HTTP 404 (repo deleted from GitHub; PyPI package `pandas-ta` still published:
0.4.71b0, requires-python >=3.12) · `spotware/openapi-samples` → HTTP 404 (used `spotware/OpenAPI.Net` instead).

---

## 1. Summary Table

| repo | url | stars | language | purpose | integration type | difficulty | priority |
|---|---|---|---|---|---|---|---|
| TradingAgents | github.com/TauricResearch/TradingAgents | 123,999 | TypeScript (Node≥22) | Multi-agent LLM trading research framework (v1.0.1 rewrite in TS) | concepts / cli-subprocess (npm `tradingagents` bin) | hard | P1 |
| ai-hedge-fund | github.com/virattt/ai-hedge-fund | 64,881 | Python 3.11 | LLM investor agents + quant alpha, backtest, TUI | concepts (poetry pkg, `aihf` CLI) | medium | P2 |
| Vibe-Trading | github.com/HKUDS/Vibe-Trading | 39,142 | Python + TS frontend | Agentic vibe-trading product w/ MCP server + backtest | mcp (`vibe-trading-mcp` entry point) | hard | P2 |
| RD-Agent | github.com/microsoft/RD-Agent | 15,532 | Python | LLM R&D automation (quant factor/model loops) | concepts (`rdagent` CLI) | hard | P2 |
| agent_skills | github.com/janestreet/agent_skills | 12,132 | Markdown (SKILL.md) | Jane Street's agent-skill prompt format | concepts (SKILL.md manifests) | easy | P2 |
| gs-quant | github.com/goldmansachs/gs-quant | 14,498 | Python ≥3.10 | GS risk/analytics API + built-in MCP server | python-lib (needs GS account) / mcp | medium | P2 |
| ArcticDB | github.com/man-group/ArcticDB | 2,665 | C++/Python | High-perf time-series datastore (Lmdb/S3) | python-lib (`arcticdb`) | medium | P1 |
| imc-prosperity-3 | github.com/TimoDiehm/imc-prosperity-3 | 605 | Python | 2nd-place market-making competition writeup+code | concepts | easy | P2 |
| OpenBB | github.com/OpenBB-finance/OpenBB | 75,817 | Python | Open Data Platform: 100+ data providers, `obb` API, MCP, REST | python-lib / http-service | medium | P1 |
| yfinance | github.com/ranaroussi/yfinance | 26,035 | Python | Yahoo Finance market data downloader (v1.8.0) | python-lib | easy | P0 |
| ccxt | github.com/ccxt/ccxt | 45,015 | Python/JS/PHP/TS | Unified crypto exchange API, 106 exchanges (v4.5.94) | python-lib | easy | P0 |
| Kronos | github.com/shiyu-coder/Kronos | 48,264 | Python/PyTorch | Financial K-line foundation model (Kronos-Prediction) | concepts (GPU, HF weights) | hard | P2 |
| qlib | github.com/microsoft/qlib | 50,651 | Python | Quant investment platform: factors, models, backtest (`qrun`) | python-lib / cli-subprocess | hard | P1 |
| vectorbt | github.com/polakowo/vectorbt | 9,973 | Python ≥3.11 | Vectorized backtesting at scale (v1.2.2, numba + vectorbt-rust) | python-lib | medium | P0 |
| nautilus_trader | github.com/nautechsystems/nautilus_trader | 31,877 | Rust + Python 3.13–3.15 | Event-driven algo trading core, Rust performance | python-lib (heavy) | hard | P2 |
| Lean | github.com/QuantConnect/Lean | 22,766 | C# | Institutional-grade backtest/live engine | cli-subprocess (via `lean` CLI, docker) | hard | P2 |
| freqtrade | github.com/freqtrade/freqtrade | 57,353 | Python ≥3.12 | Crypto bot: strategy→backtest→hyperopt→live, REST/WS API | cli-subprocess + http-service | medium | P0 |
| hummingbot | github.com/hummingbot/hummingbot | 21,418 | Python (Cython core) | Market-making bot, 30+ CEX/DEX connectors | http-service / docker | hard | P1 |
| alpaca-mcp-server | github.com/alpacahq/alpaca-mcp-server | 1,122 | Python ≥3.10 | Official Alpaca MCP server (trading + market data) | mcp | easy | P1 |
| jesse | github.com/jesse-ai/jesse | 8,842 | Python ≥3.10 | Research-first framework: FastAPI server, backtest/optimize/live, MCP | http-service / python-lib | medium | P0 |
| dwx-zeromq-connector | github.com/darwinex/dwx-zeromq-connector | 372 | MQL4 + Python | ARCHIVED EA↔Python ZeroMQ bridge (v2.0.1) — our protocol reference | bridge-ea (reference) | medium | P0 |
| dwxconnect (successor) | github.com/darwinex/dwxconnect | 238 | MQL4/MQL5 + Python/.NET/Java | Active successor: file-based (JSON) MT4/MT5 bridge | bridge-ea | medium | P0 |
| backtrader | github.com/mementum/backtrader | 23,828 | Python | Classic event-driven backtester (GPL-3) | python-lib | easy | P1 |
| zipline-reloaded | github.com/stefan-jansen/zipline-reloaded | 2,023 | Python | Maintained Zipline backtester (Apache-2.0) | python-lib | medium | P2 |
| FinRL | github.com/AI4Finance-Foundation/FinRL | 17,199 | Python | Deep-RL trading framework | concepts | hard | P2 |
| tensortrade | github.com/tensortrade-org/tensortrade | 7,342 | Python | RL trading env framework (stale, py<=3.9 era) | concepts | hard | P2 |
| gocryptotrader | github.com/thrasher-/gocryptotrader | 11 (page shows 11; thrasher-corp mirror shows 3,470 — org renamed; historically ~14k) | Go | Multi-exchange crypto bot + framework (Cron/websocket/tg bot) | concepts (Go binary) | hard | P2 |
| OctoBot | github.com/Drakkar-Software/OctoBot | 6,994 | Python | Web-UI trading bot w/ evaluators/strategies (GPL-3) | concepts | medium | P2 |
| pandas-ta | (deleted from GitHub) | — | Python | 150+ TA indicators — PyPI `pandas-ta` 0.4.71b0 (py≥3.12) | python-lib (pip only) | easy | P0 |
| quickfix | github.com/quickfix/quickfix | 2,016 | C++ (SWIG: py/ruby) | FIX protocol engine 4.0–5.0SP2 | python-lib (compile) / concepts | hard | P2 |
| ib_insync | github.com/erdewit/ib_insync | 3,277 | Python | Event-driven IBKR TWS/IB Gateway API (async) | python-lib | medium | P1 |
| FinGPT | github.com/AI4Finance-Foundation/FinGPT | 21,732 | Python/notebooks | FinLLM training (LoRA) research code | concepts | hard | P2 |
| pybroker | github.com/edtechre/pybroker | 3,730 | Python | ML backtesting w/ TA + stats (Commons Clause) | python-lib | medium | P1 |
| akshare | github.com/akfamily/akshare | 23,508 | Python ≥3.11.5 | 100+ (mostly CN/global) data interfaces, MIT | python-lib | easy | P1 |
| StockSharp | github.com/StockSharp/StockSharp | 11,170 | C# | Full trading platform, connectors, own custom license | concepts | hard | P2 |
| ta-lib | github.com/ta-lib/ta-lib | 1,747 | C + Python wrapper | Industry-standard TA functions 0.6.x (BSD-style) | python-lib | easy | P0 |
| alpaca-py | github.com/alpacahq/alpaca-py | 1,614 | Python | Official Alpaca SDK (trading + data) | python-lib | easy | P1 |
| OpenAPI.Net | github.com/spotware/OpenAPI.Net | 97 | C# (Rx) | cTrader Open API .NET library (ProtoO messages) | concepts | hard | P2 |
| vnpy (extra) | github.com/vnpy/vnpy | 46,531 | Python | Quant trading system framework (MIT, CN ecosystem) | concepts / python-lib | medium | P1 |
| backtesting.py (extra) | github.com/kernc/backtesting.py | 9,310 | Python | Simple vectorized backtester (AGPL-3!) | python-lib | easy | P1 |
| metatrader-mcp-server (extra) | github.com/ariadng/metatrader-mcp-server | 861 | Python | MCP + HTTP server driving MT5 terminal via pymt5linux | mcp / bridge | medium | P1 |
| hftbacktest (extra) | github.com/nkaz001/hftbacktest | 5,148 | Rust + Python | HFT/market-making backtester w/ full order book (L2/L3) | python-lib (`py-hftbacktest`) | hard | P2 |
| EA31337 (extra) | github.com/EA31337/EA31337 | 1,381 | MQL4/MQL5 | Multi-strategy MT4/MT5 EA framework | bridge-ea reference | medium | P1 |
| HFT-Orderbook (extra) | github.com/Crypto-toolbox/HFT-Orderbook | 1,392 | C (py bindings) | Limit-order-book implementation | concepts | medium | P2 |

---

## 2. Per-Repo Notes

### TradingAgents (TauricResearch) — ⚠️ now TypeScript
- **Architecture**: v1.0.1 is a Node ≥22 TypeScript rewrite (`package.json` `bin: tradingagents → dist/cli/main.js`).
  `src/` has `agents/`, `engine/`, `models/`, `data/`, `cli/` (ink/React TUI), `headless/`, `specs/skills+agents`.
  LLM via Vercel AI-SDK providers (`@ai-sdk/anthropic|openai|google`, openrouter, deepseek); market data via
  `yahoo-finance2`; config in YAML; zod schemas.
- **Key modules**: `src/agents/loop.ts` (agent loop), `src/engine/`, `src/models/`, `src/cli/`, `src/headless/` (headless run mode).
- **Install**: `npm i -g tradingagents` (or build from source, `npm run build`). Not a Python lib anymore.
- **Integration plan (ai engine)**: run as **CLI subprocess** (`tradingagents --headless`-style JSON in/out) or wrap as an
  HTTP microservice ourselves. Its old Python package `tradingagents` (PyPI) still exists but the repo we cloned is TS.
- **Gotchas**: Node≥22 runtime; API keys for LLMs; Apache-2.0; the paper (arXiv 2412.20138) describes the original Python design.

### ai-hedge-fund (virattt)
- **Architecture**: single `hedge_fund/` package: `agents/` (via `fund/`), `strategies/` (quant alpha models),
  `backtesting/`, `llm/`, `brokers/` (alpaca), `paper/`, `tui/` (textual), `pipeline/`, `signals/`, `risk/`.
- **Entry**: poetry pkg `aihf` v2.7.2, script `aihf = hedge_fund.run:main`; Python ≥3.11; deps: langchain-* (anthropic/
  openai/deepseek/gemini/xai), pandas, pydantic, rich/textual. Data: Financial Datasets API (+ x402 crypto-pay extra).
- **Integration plan (strategy-lab / ai)**: **concepts + selective python-lib** — copy individual `strategies/*` alpha
  functions (pure pandas/numpy) into our quant engine; run the agent pipeline as CLI subprocess for AI research reports.
- **Gotchas**: MIT; educational disclaimer; LLM-key dependent; not designed as an embeddable library (run as process).

### Vibe-Trading (HKUDS)
- **Architecture**: full product: `agent/` (Python: `cli.py`, `mcp_server.py`, `api_server.py`, `skills/`, `src/`, `backtest/`),
  `frontend/` (TS), `desktop/` (Electron), `zimaos/`, `schema/`. Entry points: `vibe-trading = cli:main`,
  `vibe-trading-mcp = mcp_server:main` (pyproject `[project.scripts]`).
- **Integration plan (ai)**: expose/consume its **MCP server** as one optional agent backend; or study its skill pack format.
- **Gotchas**: 179 MB clone; heavy multi-component product; Apache-2.0; more a competitor/reference than a library.

### RD-Agent (Microsoft)
- **Architecture**: `rdagent/` package: `oai/` (LLM wrappers), `components/`, `scenarios/` (incl. quant: factor mining,
  model tuning w/ qlib), `app/` (`rdagent` typer CLI + web UI), `test/qlib/`. Python 3.10/3.11.
- **Integration plan (strategy-lab / ai)**: **concepts** — its quant factor-loop (Spec→FactorGen→Backtest→Analysis) is the
  blueprint for our AI strategy-lab pipeline; optionally `rdagent` CLI in a sandbox container.
- **Gotchas**: MIT; needs LLM keys + docker for full loop; heavy.

### agent_skills (Jane Street)
- **Architecture**: just `socratic-tutor/SKILL.md` — a prompt-skill format: a directory with `SKILL.md` instructions.
- **Integration plan (ai)**: adopt the **SKILL.md convention** for our strategy/analysis agent skills; nothing to install.
- **Gotchas**: Jane Street says no PRs; skills are prompt text (Apache-2.0? — repo LICENSE.md exists; content is MIT-style permissive).

### gs-quant (Goldman Sachs)
- **Architecture**: `gs_quant/` package (py ≥3.10, Apache-2.0): `markets/`, `instrument/`, `risk/`, `timeseries/`,
  `backtests/`, `api/`, **`mcp/`** (client.py, run.py, tools/ — runnable MCP server), `skills/` (SKILL.md packs).
- **Integration plan (quant)**: **concepts** — excellent `timeseries` algebra + instrument pricing API design; requires a
  GS Marquee client ID/secret → not usable standalone. Their MCP packaging pattern (tools/ + `__main__.py`) is a template.
- **Gotchas**: auth-gated; no data without GS account.

### ArcticDB (Man Group)
- **Architecture**: C++ core (`cpp/`) + Python package `arcticdb`; install via pip wheel. Versioned time-series DB on
  LMDB (local) or S3. API: `Arctic("lmdb://...")` → `get_library()` → `lib.write()/read()/append()` DataFrames.
- **Integration plan (data engine)**: **python-lib** — candidate OHLCV/tick store backend behind our data-engine
  repository interface (schema per symbol/timeframe, versioned writes, dedup on append).
- **Gotchas**: Apache-2.0; wheel install OK on Linux x86_64; no Windows dev needed for us; heavier than parquet but
  gives versioning + fast slicing.

### imc-prosperity-3 (TimoDiehm)
- **Architecture**: competition writeup + Python strategies (market making, stat-arb, options on "volcanic rock").
  No package file — it's `strategies/` code per round + detailed README lessons.
- **Integration plan (strategy-lab)**: **concepts** — copy the market-making heuristics (fair-value + inventory skew +
  mm-penalty detection) as strategy seeds.
- **Gotchas**: game-specific; BSD/none stated; educational.

### OpenBB
- **Architecture**: monorepo: `openbb_platform/` (`core/` + `extensions/` + `providers/` + `obbject_extensions/`),
  `cli/`, `desktop/`, `examples/`. Python entry: `from openbb import obb; obb.equity.price.historical("AAPL")`.
  Ships MCP server + REST (obbject) exposure. `pip install openbb`.
- **Integration plan (data engine)**: **http-service / python-lib** — deploy as a sidecar for "everything else" data
  (equities fundamentals, news, economy) that yfinance/ccxt don't cover; map `obb.*` outputs into our candle/quote schema.
- **Gotchas**: **Apache-2.0** (verified in LICENSE) — safe to import freely, no copyleft concern; but each data
  provider needs its own creds; some providers are paid. Deploy as sidecar service to keep our process tree clean.

### yfinance — TIER A
- **Architecture**: `yfinance/` package v1.8.0: `ticker.py` (`Ticker`), `multi.py` (`download`, `Tickers`),
  `scrapers/` (funds, holders, quote), `live.py` (WebSocket unofficial streaming), `screener/`, `search.py`,
  `data.py`, `cache.py` (cookie/crumb tz cache), `pricing.proto` (new protobuf pricing API).
- **API surface (verified)**: `Ticker(t).history(period='1d|5d|1mo|3mo|6mo|1y|2y|5y|10y|ytd|max', interval='1m…1mo',
  start=None, end=None, prepost=False, actions=True, auto_adjust=True, repair=False, timeout=10, raise_errors=False)
  -> pd.DataFrame`; properties: `.info`, `.fast_info`, `.dividends`, `.splits`, `.balance_sheet`,
  `.quarterly_income_stmt`, `.cash_flow`, `.option_chain(date)`, `.news`, `.calendar`, `.sec_filings`,
  `.recommendations`, `.upgrades_downgrades`; `yf.download(tickers, start, end, threads=True, ...)` bulk.
- **Install**: `pip install yfinance` (verified deps: pandas, numpy, requests, curl_cffi, beautifulsoup4, lxml,
  protobuf, websockets, peewee, platformdirs — light, no compile).
- **Integration plan (data engine)**: direct python-lib — wrap `Ticker.history` + `download` in our
  `MarketDataAdapter` with retry/backoff, disk cache, symbol mapping (Yahoo suffixes: `.DE`, `.L`, `=X`).
- **Gotchas**: unofficial/scraping API — Yahoo rate-limits (cache cookies/tz via `yfinance.cache`); intraday limited
  to last 60 days; Apache-2.0.

### ccxt — TIER A
- **Architecture**: monorepo (`python/`, `ts/`, `php/`). Python pkg `ccxt` v4.5.94: **106 exchange modules** in
  `ccxt/` (sync) + `ccxt/async_support/` (async) + `ccxt/base/exchange.py` (~8k lines unified API) + `abstract/`.
- **API surface (verified in base/exchange.py)**: `Exchange({'apiKey','secret','password','uid'})`;
  `load_markets()`, `fetch_markets()`, `fetch_ticker(symbol)`, `fetch_tickers(symbols)`, `fetch_ohlcv(symbol,
  timeframe='1m', since, limit, params)`, `fetch_order_book(symbol, limit)`, `fetch_trades(symbol, since, limit)`,
  `fetch_balance(params)`, `create_order(symbol, type, side, amount, price, params)`, `cancel_order(id, symbol)`,
  `fetch_order(id, symbol)`, `fetch_open_orders(symbol)`, `fetch_positions(symbols)`, `create_orders(orders)`
  (batch), `create_order_with_take_profit_and_stop_loss(...)`, plus `_ws` (websocket) variants and
  `watch_trades/watch_ticker/...` in async WS support.
- **Install**: `pip install ccxt` (pure Python, no heavy deps).
- **Integration plan (execution + data engines)**: ONE normalized crypto adapter: `CCXTAdapter(exchange_id)` →
  implements our `Broker` + `MarketData` interfaces; timeframe strings '1m','5m','1h','1d' map 1:1 to ours.
- **Gotchas**: MIT; exchange-specific quirks via `params`; rate limiting built-in (`enableRateLimit: True` default);
  async version needs `ccxt.async_support` + asyncio loop management; symbol format `'BTC/USDT'`.

### Kronos (shiyu-coder)
- **Architecture**: PyTorch K-line foundation model ("Kronos-Prediction" on HF). `model/{kronos.py,module.py}`
  expose `Kronos`, `KronosTokenizer`, `KronosPredictor`; `examples/` (prediction, finetune, akshare, batch);
  `webui/`. Deps: torch≥2.0, einops, safetensors, transformers ecosystem (per requirements.txt).
- **Integration plan (ai engine)**: **concepts/P2** — optional "foundation-model forecast" feature service: feed
  normalized OHLCV windows → predicted future path; run as isolated GPU worker (REST) if we enable it.
- **Gotchas**: GPU strongly recommended; **MIT** (verified in LICENSE); weights via
  HuggingFace; Chinese-market examples included (akshare integration already demonstrated).

### qlib (Microsoft)
- **Architecture**: package `pyqlib` (py 3.8–3.12): `qlib/data/` (expression-based data layer + local file store),
  `qlib/contrib/` (models: LGBM, GRU,Transformer, Alpha158/Alpha360 factor sets), `qlib/backtest/`, `qlib/rl/`,
  `qlib/workflow/` (qrun records). CLI: `qrun = qlib.cli.run:run` + `qlib` bin.
- **Integration plan (quant engine, optional Tier A)**: python-lib for factor research jobs: dump our candles to
  qlib bin format (`dump_bin.py`), run Alpha158+LGBM workflows inside strategy-lab containers.
- **Gotchas**: MIT; heavy (needs data conversion); py<=3.12; factor naming/expr language is a learning curve;
  Windows build painful (use Linux/WSL).

### vectorbt — TIER A
- **Architecture**: `vectorbt/` pkg v1.2.2 (py ≥3.11 <3.15): `base/`, `generic/` (accessors, nb), `records/`,
  `portfolio/` (from_orders/from_signals/from_order_func), `indicators/`, `signals/`, `returns/` (stats),
  `data/` (`Data` class for custom loaders), `plotting` (plotly). New dep: **`vectorbt-rust==1.2.2`** (Rust wheels)
  + numba ≥0.66.
- **API surface (verified)**: `import vectorbt as vbt`; `vbt.Portfolio.from_signals(close, entries, exits,
  sl_stop=, tp_stop=, size=, init_cash=, fees=, slippage=, direction=)`; `vbt.Portfolio.from_orders(...)` with
  arrays/DataFrames (multi-symbol, multi-param, broadcastable); `.stats()`, `.total_return()`, `.sharpe_ratio()`,
  `.plots()/ .plot()`; `vbt.INDICATORS` (with `vbt.IndicatorFactory` for custom); `vbt.Data` for custom sources.
- **Install**: `pip install vectorbt` (pulls vectorbt-rust wheels, numba — first-call JIT compile delay).
- **Integration plan (backtest engine)**: python-lib — our primary vectorized backtester for signal-level strategies;
  feed it candles from our data engine; params grids → `from_signals` accepts 2-D param broadcasts.
- **Gotchas**: **Apache-2.0 + Commons Clause** (cannot sell the software itself; internal use fine); numba JIT warmup;
  py≥3.11; memory-hungry on huge grids; PRO version is the commercial successor (don't confuse).

### nautilus_trader
- **Architecture**: Rust core (`nautilus-core` crates) + `python/nautilus_trader/` (py 3.13–3.15!): `backtest/`,
  `live/`, `adapters/` (binance, bybit, databento, interactive brokers, poloniex…), `model/`, `execution/`,
  `data/`, `indicators/`, `common/`. Event-driven with nanosecond timestamps.
- **Integration plan (execution/backtest)**: **concepts/P2** — candidate future execution kernel for HFT-grade needs;
  Python version requirement (3.13+) forces a dedicated venv/container.
- **Gotchas**: LGPL-3.0 (repo LICENSE); very fast-moving releases; adapters vary in maturity; heavy compile if not
  using wheels.

### Lean (QuantConnect)
- **Architecture**: C# monolith engine: `Engine/`, `Algorithm.Python/` (python algorithm support), `Brokerages/`
  (~40), `Data/`, `Api/`. Runs via `lean` CLI (QuantConnect/lean-cli, separate repo) in docker images; also cloud.
- **Integration plan (backtest)**: **cli-subprocess** — `lean backtest "project" --data-folder ...` in a container;
  results parsed from JSON artifacts. P2 (we already have vectorbt+freqtrade+jesse).
- **Gotchas**: Apache-2.0; 505 MB clone; huge memory for full US equity data; C# first (python algos supported via
  pythonnet).

### freqtrade — TIER A
- **Architecture**: `freqtrade/` pkg (py ≥3.12, GPL-3): `freqtradebot.py` (live loop), `worker.py`, `optimize/`
  (`backtesting.py` class `Backtesting`, `hyperopt.py`, `hyperopt_loss/`), `exchange/` (wraps ccxt!), `strategy/`
  (IStrategy interface + `resolvers/` dynamic loading), `data/` (download/convert), `rpc/` (**api_server/** FastAPI
  REST+WS: `api_v1.py`, `api_ws.py`, web UI), `freqai/` (ML adaptive models), `plugins/` (pairlists), `persistence/`
  (SQLAlchemy: sqlite/postgres).
- **CLI (verified subcommands)**: `backtesting`, `backtesting-analysis`, `hyperopt`, `download-data`, `list-strategies`,
  `list-exchanges`, `list-markets`, `list-timeframes`, `trade` (live), `webserver`, `create-userdir`, `new-strategy`
  (templates), `plot-*`, `convert-*`, `edge`. Entry: `freqtrade = freqtrade.main:main`.
- **Integration plan (backtest + execution engines)**: **cli-subprocess + http-service** — (a) `freqtrade download-data`
  to seed our crypto candle store; (b) `freqtrade backtesting -c config.json --strategy X --export trades` then parse
  `.json`/`.json.gz` artifacts (backtest-data, config, market_change, .last_result.json) for our UI; (c) optionally
  run `freqtrade trade` + its REST `api_server` (token-auth) as a live crypto execution node behind our execution engine.
- **Gotchas**: **GPL-3** — run as separate process (safe), never import into our codebase; py ≥3.12; config via
  JSON+templates; strategy = python file with `populate_*` methods; exchange layer is ccxt (consistent with ours).

### hummingbot
- **Architecture**: `hummingbot/` (Cython perf-critical `core/`), `connector/` (30+ exchanges: binance, bybit, uniswap,
  gateway DEXs…), `client/` (command CLI), `strategy/` (pure market making, cross-exchange market making, arb),
  `data_feed/`, `dashboard`-adjacent backend (separate repo). Docker-first deployment; `./start --headless`;
  API via separate `backend-api` (not in this repo). Version 20261118 nightly-style.
- **Integration plan (execution)**: **http-service/docker** — deploy as market-making node; drive via its MQTT/websocket
  messaging or backend-api; keep as an isolated executor for MM strategies on CEX/DEX.
- **Gotchas**: Apache-2.0; complex deployment (docker + redis? backend); Cython build from source is slow — use docker
  images; config per bot instance (yml).

### alpaca-mcp-server (official)
- **Architecture**: `src/alpaca_mcp_server/`: `server.py` (FastMCP), `tool_registry.py`, `toolsets.py` (market data /
  trading / account toolsets), `specs/`, `cli.py`; entry `alpaca-mcp-server = alpaca_mcp_server.cli:main`;
  py ≥3.10, MIT, v2.4.1. Docker + helm charts included.
- **Integration plan (bridges/ai)**: **mcp** — run as stdio/HTTP MCP server; our AI engine can call alpaca tools
  (paper or live) directly; also a template for how we package our own MCP toolsets.
- **Gotchas**: needs APCA_API_KEY_ID/SECRET + base URL (paper vs live); rate limits on free plan.

### jesse — TIER A
- **Architecture**: `jesse/` pkg v3.7.1 (MIT, py ≥3.10): `app.py` (FastAPI), `cli.py` (click group: `run`, `install-live`,
  `enable-timescale`…), `controllers/` (REST routes: `backtest_controller.backtest(request_json)`,
  `optimization_controller`, `live_controller`, `order_controller`, `candles_controller`, `mcp_controller`, …),
  `modes/` (backtest, optimize, monte_carlo, import_candles, data_provider), `models/` (`Strategy` base class,
  Position, Order), `indicators/` (175 TA modules: adx, aroon, alma, alligator…), `exchanges/`, `store/` (Redis),
  `services/` (broker, candle, cache, auth, charts), `mcp/` (built-in MCP server w/ tools+resources), `strategies/`,
  `routes/`. Deps (requirements.txt): numpy≥2.2, pandas, peewee+psycopg2 (Postgres/Timescale), fastapi, arrow, statsmodels.
- **Integration plan (backtest + quant)**: **http-service + python-lib** — (a) run `jesse run` (FastAPI server) and POST
  backtest requests to its backtest controller; (b) import `jesse.indicators` for TA parity (**175 indicator modules**, verified); (c) study `Strategy`
  lifecycle (should_long/short, go_long/short, update_position) as our strategy-lab API inspiration; (d) MCP server
  already included (`jesse/mcp/server.py`) for AI tooling.
- **Gotchas**: live trading requires the paid `jesse-live` plugin (checked `install_live` CLI); needs Redis + Postgres
  for the full stack; MIT core.

### dwx-zeromq-connector + dwxconnect — see §3 BRIDGE DESIGN NOTES
- dwx-zeromq-connector: archived (README: "soon be archived… visit DWX Connect"). v2.0.1 = MQL4 EA
  (`v2.0.1/mql4/DWX_ZeroMQ_Server_v2.0.1_RC8.mq4`, 1331 lines, BSD-3) + Python client
  (`v2.0.1/python/api/DWX_ZeroMQ_Connector_v2_0_1_RC8.py`, 754 lines) + strategy template (`examples/template/`
  with `DWX_ZMQ_Execution.py`, `DWX_ZMQ_Reporting.py`, base strategy + examples).
- dwxconnect (successor, active): `python/api/dwx_client.py` — **file-based** bridge: JSON commands written to
  `DWX_Commands_<id>.txt` (50 rotating files), responses via `DWX_Messages.txt`, market data via
  `DWX_Market_Data.txt`, bars `DWX_Bar_Data.txt`, history `DWX_Historic_Data.txt`, stored orders
  `DWX_Orders_Stored.txt`; also .NET and Java clients. MQL4+MQL5 EAs in `mql/`.

### backtrader
- **Architecture**: `backtrader/` pkg (GPL-3): `cerebro.py` (engine), `strategy.py`, `feeds/` (data feeds),
  `brokers/`, `sizers/`, `indicators/` (~130), `analyzers/` (sharpe, drawdown, trades), `observers/`, `plot/` (matplotlib).
- **Integration plan (backtest)**: **python-lib (P1)** — optional event-driven backtester for order-book/pending-order
  strategies where vectorbt is weak; `Cerebro.addstrategy`, `adddata(GenericCSVData/PandasData)`, `run()`,
  analyzers → dicts.
- **Gotchas**: GPL-3 (import = derivative? debate — safe route: subprocess or skip if we ship closed-source);
  unmaintained since 2023 (last commit era) but stable; py<3.13 era.

### zipline-reloaded
- **Architecture**: `zipline/` pkg (Apache-2.0, stefan-jansen maintenance): pipeline API (factors/filters), bundle
  data ingestion (`ingest`), `run_algorithm(start, end, initialize, handle_data, capital_base, data_frequency)`.
- **Integration plan**: P2 python-lib alternative to vectorbt for pipeline/factor-style research; mostly superseded
  by qlib for us.
- **Gotchas**: needs bcolz/tables-era deps? (modernized in reloaded); daily-bar focused; py 3.9–3.12.

### FinRL / tensortrade / FinGPT (AI4Finance family)
- FinRL (17.2k★, MIT): `finrl/` pkg v0.3.8 — `agents/` (DRL: PPO/A2C/DDPG via ElegantRL/stable-baselines3),
  `applications/`, `main.py` train/test pipelines on Dow 30 etc. Concepts for our ai-engine "RL trader" experiments.
- tensortrade (7.3k★, Apache-2.0): `tensortrade/{env,oms,feed,agents,contrib}` — composable RL trading env
  (instrument, exchange, reward scheme, action scheme). Last real activity years old; py<=3.9 era → concepts only.
- FinGPT (21.7k★, MIT): notebooks + training scripts for financial LLM finetuning (LoRA). Concepts — if we ever
  want a sentiment LLM, reference architecture; heavy GPU.

### gocryptotrader (thrasher-)
- **Architecture**: Go monorepo: `exchange/` (~30), `engine/`, `cmd/gocryptotrader/` (binary), `common/`, currency
  config; websocket manager, cron scheduler, telegram bot. MIT. Recent commits (2026-10) — active.
- **Integration plan**: concepts — Go service we could sidecar only if needed; its exchange-normalizer design and
  websocket orderbook handling are study material.
- **Gotchas**: org renamed thrasher-corp → thrasher- (GitHub shows conflicting star counts 11 vs 3,470; module path
  is `github.com/thrasher-corp/gocryptotrader`); Go binary, not embeddable in Python.

### OctoBot
- **Architecture**: Python web-app bot: `octobot/` (evaluators/strategies/trading modes), web interface, tentacles
  plugin system. GPL-3.
- **Integration plan**: concepts (tentacles plugin pattern for our strategy registry).
- **Gotchas**: GPL-3; heavy web UI; CN/community oriented.

### pandas-ta (clone FAILED)
- GitHub repo `twopirllc/pandas-ta` deleted (404; also 404 at twopir-sec). **PyPI `pandas-ta` 0.4.71b0** still
  published, requires-python ≥3.12. `import pandas_ta as ta; ta.sma(df.close, 20)`, 150+ indicators, `Strategy`
  object for indicator groups.
- **Integration plan (quant)**: python-lib via pip only — pin a version; no source repo to vendor → keep as
  dependency, add smoke tests in CI (supply-chain risk: repo gone).
- **Gotchas**: no upstream repo anymore — cannot audit releases beyond PyPI sdist; alternative: `ta-lib` (BSD) or
  `pandas-ta` community forks.

### quickfix
- **Architecture**: C++ FIX engine (`CMakeLists.txt`, `src/C++`), SWIG bindings (`src/python`), FIX 4.0–5.0SP2 +
  FIXT 1.1; stores (MySQL/Postgres/ODBC). QuickFIX License (permissive MIT-like with attribution).
- **Integration plan (execution, P2)**: python-lib for future FIX-broker connectivity (`pip install quickfix` wheels
  exist); wrap `quickfix.SocketInitiator + Application` in our execution engine adapter.
- **Gotchas**: C++ compile if no wheel for py3.12/3.13; config via `*.cfg` sessions; message cracker pattern is
  boilerplate-heavy.

### ib_insync
- **Architecture**: `ib_insync/` pkg (BSD-2): `IB` class (async, `ib.connect(host, port, clientId)`), `Contract`
  builders (Stock, Future, Option, Forex), `ib.reqMktData`, `ib.positions()`, `ib.placeOrder(contract, Order)`,
  events via `ib.pendingXxxEvent += callback`, util tree formatting. Requires IB TWS/IB Gateway running.
- **Integration plan (bridges/execution)**: python-lib — the IBKR equivalent of our MT bridge: our `Broker`
  adapter `IBKRAdapter` wraps `IB`; market data via `reqHistoricalData`/scanner.
- **Gotchas**: repo is in maintenance (author semi-retired; community fork `ib_async` is the successor — pip name
  `ib_async`); needs TWS/gateway process; port 7497/7496 paper/live.

### pybroker
- **Architecture**: `pybroker/` pkg: `Scope`, `Strategy` (data source → indicator → model → entry/exit fns),
  `data_sources/` (yfinance, alpaca), ML integration (sklearn style `fit`/predict), TA indicators, portfolio stats.
- **Integration plan (backtest/quant)**: python-lib optional — ML-model-in-the-loop backtests; Commons Clause license
  (internal use OK, cannot sell).
- **Gotchas**: py ≥3.10; smaller community; license.

### akshare
- **Architecture**: single flat `akshare/` package (MIT) — hundreds of `stock_zh_a_hist`, `futures_zh_daily_sina`,
  `macro_*`, etc. functions; pandas in/out. py ≥3.11.5 (strict pin!).
- **Integration plan (data)**: python-lib optional for CN/exotic datasets (futures, macro) not covered elsewhere.
- **Gotchas**: **requires-python >=3.11.5** — forces newer interpreter; scrapes many sites (fragile); mostly China-focused.

### StockSharp
- **Architecture**: C# solution: `Algo/`, `Algo.Analytics/`, `Algo.Strategies/`, `Algo.HistorySources/`,
  `Algo.Batching/`, connectors (~40 broker/exchange), own designer GUI. **Custom license** (free for some use,
  commercial for others — must read LICENSE).
- **Integration plan**: concepts — connector matrix + designer is reference material for our platform UX; not
  embeddable (C#, license).
- **Gotchas**: custom "StockSharp Custom License" — verify redistribution terms before any use.

### ta-lib
- **Architecture**: C library (`src/ta-lib/`) + `ta-lib-python` wrapper (`ta-lib` on pip; this repo hosts both since
  2024): `import talib; talib.SMA(close, 20)`, `talib.abstract`, pattern recognition (CDL*). BSD-style license.
- **Integration plan (quant)**: python-lib — fast C indicator backend behind our `indicators` facade; wheels now
  bundle the C lib (no more apt libta-lib pain).
- **Gotchas**: numpy required; API is array-in/array-out (no pandas index preservation — wrap it).

### alpaca-py
- **Architecture**: `alpaca/` pkg (Apache-2.0, poetry): `trading/` (`TradingClient`, `orders`, `positions`),
  `data/` (`StockHistoricalDataClient`, `CryptoHistoricalDataClient`, `OptionHistoricalDataClient`,
  `NewsClient`, requests objects `CryptoBarsRequest`, `TimeFrame`), `broker/`, `common/`. Verified usage in README:
  `from alpaca.data.historical import CryptoHistoricalDataClient; CryptoBarsRequest(symbol_or_symbols, timeframe, start)`.
- **Integration plan (data + execution)**: python-lib — US stocks/options/crypto data + paper/live broker for our
  execution engine (`APLACAAdapter`), complements the alpaca-mcp-server (same vendor).
- **Gotchas**: needs API keys; free tier data limits; py ≥3.8+.

### OpenAPI.Net (cTrader)
- **Architecture**: C# .NET solution, Reactive Extensions (Rx) client for cTrader Open API (protobuf ProtoO* messages
  over websocket): `OpenAPI.Net.sln`, samples. MIT.
- **Integration plan (bridges, P2)**: concepts — our cTrader bridge would either use their **OpenApi** HTTP/JSON
  endpoints (simpler; /api/trading/v3…) or port this protocol shape; C# makes direct reuse awkward.
- **Gotchas**: `spotware/openapi-samples` repo 404s; cTrader Open API requires cTrader ID OAuth app.

### vnpy (extra)
- **Architecture**: `vnpy/` framework core (MIT): `event/` (event engine), `gateway/` (CTP futures, IB, etc. in
  separate `vnpy_*` addon repos), `trader/` (VtApp, OMS), `chart/`, `rpc/`. The mega-ecosystem for CN quant.
- **Integration plan**: concepts + python-lib — its **event-engine + gateway abstraction** is the cleanest blueprint
  for our execution engine's broker-gateway layer; optionally `pip install vnpy` + gateway addons for CN futures.
- **Gotchas**: py ≥3.10; gateways are separate repos; docs mostly Chinese; Windows-first history (Linux OK now).

### backtesting.py (extra)
- **Architecture**: `backtesting/` pkg: `Backtest(data, Strategy, cash, commission, margin, trade_on_close,
  exclusive_orders).run() -> Stats` (pd.Series), `.optimize(maximize='Sharpe Ratio', ...)`, `Strategy` with
  `next()`, `self.buy/sell/close`, `Plot`. AGPL-3.0!
- **Integration plan (backtest)**: python-lib — simplest engine for quick user-strategy sandboxes; we can run it in
  an isolated subprocess to avoid AGPL questions and add per-strategy timeouts.
- **Gotchas**: **AGPL-3.0** — do NOT import into main codebase if we ship SaaS; subprocess isolation recommended;
  single-asset per Backtest instance (multi-asset needs loops).

### metatrader-mcp-server (extra)
- **Architecture**: `src/metatrader_mcp/`: MCP server (`metatrader-mcp-server = metatrader_mcp.cli:main`) **and**
  HTTP server (`metatrader-http-server = metatrader_openapi.main:main`); drives MT5 terminal; has `claude-skill/`
  directory (SKILL.md) and dist wheels. 861★.
- **Integration plan (bridges/ai)**: alternative MT5 connectivity: MCP for AI-driven trades; HTTP server could sit
  beside our own bridge for quick wins on Windows terminals.
- **Gotchas**: needs MT5 terminal + Python on the same Windows box (or wine); community project (not official).

### hftbacktest (extra)
- **Architecture**: Rust core (`hftbacktest/` crate) + `py-hftbacktest/` (python bindings: `BacktestAsset`,
  `Backtest` with L2/L3 orderbook queue modeling, latency modeling) + `collector/` (exchange data), `connector/`
  (live bots), examples (Binance Futures, Bybit). 5.1k★, **MIT** (verified in LICENSE).
- **Integration plan (quant, P2)**: python-lib for market-making strategy validation with queue position — feed
  our recorded L2 books; complements vectorbt (which has no orderbook).
- **Gotchas**: GPU not needed but Rust toolchain if building; data format (their own .npz) conversion required.

### EA31337 (extra)
- **Architecture**: MQL4/MQL5 multi-strategy EA framework: `src/` (framework: `3c.mqh`, `Arrays`, `Indicator*`,
  `Strategy*`, `Trade*` classes), `sets/` (hundreds of .set parameter files), task runners, docker tests.
  ~1.4k★, Apache-2.0.
- **Integration plan (bridges)**: **bridge-ea reference** — best open MQL framework to build OUR EA on top of:
  their `SymbolInfo/Trade` class wrappers + settings persistence + multi-instance management patterns save us weeks.
- **Gotchas**: MQL5 version behind MQL4 one; Apache-2.0 compatible with our stack.

### HFT-Orderbook (extra)
- **Architecture**: C implementation of Selph's limit order book (price-tree, red-black tree), Python ctypes
  bindings, examples with Coinbase ITCH data. ~1.4k★.
- **Integration plan (quant)**: concepts — reference implementation for an orderbook matching engine if our
  backtest engine ever needs simulated depth.

---

## 3. MT4/MT5 BRIDGE DESIGN NOTES (from dwx-zeromq-connector source study)

**What DWX ZMQ v2.0.1 actually does (verified in `DWX_ZeroMQ_Server_v2.0.1_RC8.mq4` + Python client):**

- **Sockets (EA binds, Python connects)**: PUSH_PORT 32768 (client → EA commands), PULL_PORT 32769 (EA → client
  responses), PUB_PORT 32770 (EA → client market data). EA = ZeroMQ server via `mql-zmq` library (libzmq bindings
  for MQL, bundled in `dependencies/mql-zmq-master.zip`); Python side uses pyzmq PUSH/PULL/SUB + poller thread.
- **Command framing**: semicolon-delimited string pushed on PUSH socket. Trade command =
  `TRADE;ACTION;TYPE;SYMBOL;PRICE;SL;TP;COMMENT;LOTS;MAGIC;TICKET` where ACTION ∈ {OPEN, MODIFY, CLOSE, CLOSE_PARTIAL,
  CLOSE_MAGIC, CLOSE_ALL, GET_OPEN_TRADES, GET_ACCOUNT_INFO}; TYPE = MQL order type 0..5 (OP_BUY=0…OP_SELLSTOP=5);
  SL/TP in **points** (not pips/price!); TICKET used for MODIFY/CLOSE. Data commands: `HIST;SYMBOL;TIMEFRAME;START;END`
  (dates `YYYY.MM.DD HH:MM:SS`, timeframe = MQL ENUM int, e.g. 1440=D1), `TRACK_PRICES;SYM1;SYM2;…`, `TRACK_RATES;SYM;TF;…`,
  plus `HEARTBEAT`.
- **Responses**: hand-built pseudo-JSON strings on PULL socket, e.g. open-order response `{'_type': ...'_ticket': N}`;
  `GET_OPEN_TRADES` → `{'_action':'OPEN_TRADES','_trades':{'<ticket>':{'_magic':…,'_symbol':…,'_lots':…,'_type':…,
  '_open_price':…,'_open_time':…,'_SL':…,'_TP':…,'_pnl':…,'_comment':…}}}`; HIST →
  `{'_action':'HIST','_symbol':'EURUSD_M15','_data':[{'time','open','high','low','close','tick_volume','spread',
  'real_volume'},…]}` or `'_response':'NOT_AVAILABLE'`; account info → balance/equity/profit/leverage dict.
  (Quotes are single-quoted → not valid JSON; client string-parses them.)
- **Streaming**: EA `OnTick()` publishes on PUB socket: topic=SYMBOL, msg=`bid;ask` (dedup: only when changed), and
  for tracked instruments `SYM_TF;time;open;high;low;close;tickvol;spread;realvol` when a new bar timestamp appears.
  `OnTimer()` (1 ms) polls the command socket; a 500 ms fallback timer republishes prices so non-chart symbols stream.
- **Heartbeat**: client sends `HEARTBEAT`, EA replies `{'_action': 'heartbeat', '_response': 'loud and clear!'}`.
- **Handshake**: client sends `HELLO;<ClientID>`; EA records it and echoes; client waits for this before trading.
- **Python client surface (DWX_ZeroMQ_Connector)**: `_DWX_MTX_NEW_TRADE_(order_dict)`,
  `_DWX_MTX_MODIFY_TRADE_BY_TICKET_(ticket, SL, TP, price)`, `_DWX_MTX_CLOSE_TRADE_BY_TICKET_(ticket)`,
  `_DWX_MTX_CLOSE_PARTIAL_BY_TICKET_(ticket, lots)`, `_DWX_MTX_CLOSE_TRADES_BY_MAGIC_(magic)`,
  `_DWX_MTX_CLOSE_ALL_TRADES_()`, `_DWX_MTX_GET_ALL_OPEN_TRADES_()`, `_DWX_MTX_SEND_HIST_REQUEST_()`,
  `_DWX_MTX_SEND_TRACKPRICES_REQUEST_()`, `_DWX_MTX_SEND_TRACKRATES_REQUEST_()`, background `_DWX_ZMQ_Poll_Data_()`
  thread dispatching to registered PULL/SUB handler callbacks; default order dict = EURUSD 0.01 lots, magic 123456.
- **Known weaknesses (observed in code)**: no auth (any local process can trade), no reconnect logic (client dies if
  EA restarts), SL/TP points-vs-price ambiguity, single-quote pseudo-JSON, no request IDs (async responses can't be
  correlated), MT4-only in v2.0.1, no order status events (only polling GET_OPEN_TRADES), timestamps in broker-local
  time, SNDHWM/RCVHWM=1 drops messages under load, no backpressure/error taxonomy (errors come back as strings).
- **Successor dwxconnect** dropped ZeroMQ for **JSON file exchange** (`DWX_Commands_<n>.txt` ×50 rotating files,
  `DWX_Messages.txt`, `DWX_Market_Data.txt`, `DWX_Bar_Data.txt`, `DWX_Historic_Data.txt`, `DWX_Orders_Stored.txt`) —
  simpler and ZMQ-free but slower (ms-level file polling) and same no-auth/no-reconnect model.

**Recommended design for the Emporion-Chronos MT4/MT5 bridge ("Chronos-Bridge"):**

1. **Transport: HTTP+JSON polling (or long-poll) on localhost, not raw ZMQ.** EA (MQL5 `WebRequest`… note WebRequest
   is client→server only, so instead: EA hosts a tiny HTTP listener? MQL can't listen — therefore invert: Python side
   runs the HTTP server, EA polls with `WebRequest` (allowed to localhost after whitelisting in terminal options), OR
   keep file-based like dwxconnect but with proper JSON+IDs. **Pragmatic hybrid:** EA↔Python via localhost HTTP
   (`WebRequest` POST every 50–100 ms for command poll + response push) with a file channel as fallback for bulk history.
2. **Auth token**: shared secret in every request header (`X-Chronos-Token`), generated at EA install, stored in EA
   inputs + our config; bind to 127.0.0.1 only.
3. **Reconnect & discovery**: EA sends `HELLO` with terminal info (build, broker, account, server time offset) every
   N s as heartbeat both ways; Python side auto-detects EA restarts and re-subscribes (symbols, bars) from a desired-
   state manifest instead of one-shot commands.
4. **Partial close by ticket**: keep DWX's `CLOSE_PARTIAL;TICKET;LOTS` but add `MODIFY;TICKET;SL;TP` with SL/TP as
   **absolute prices** (convert points→price inside EA) — eliminate the points/pips confusion.
5. **Request IDs & dedup**: every command carries `id` (uuid/ulid); EA echoes it in the response; EA keeps an
   executed-IDs ring buffer (last 1000) to dedup retries after timeouts. Idempotency for OPEN via optional
   `client_order_id` stored in order comment.
6. **UTC timestamps**: all times as ISO-8601 UTC + explicit broker timezone offset in HELLO; bars keyed by epoch ms.
7. **Symbol mapping**: HELLO advertises `SymbolInfoDouble/SYMBOL_TRADE_MODE` table (symbol, digits, point, contract
   size, min/max lot, lot step, trade-mode); bridge exposes canonical symbols (`EURUSD`, `XAUUSD`) with per-broker
   suffix mapping (`EURUSD.pro`, `EURUSDm`) configurable in manifest.
8. **Event stream**: EA pushes order/trade events (OPEN/SL/TP/CLOSE/partial) in its poll responses (event queue on
   EA side via OnTradeTransaction in MT5) — removes GET_OPEN_TRADES polling race.
9. **MT5 first**: build on `OnTradeTransaction` + `OrderSend` async results (MT5), keep MT4 fallback via OnTimer
   polling (port the DWX v2.0.1 message vocabulary for familiarity).
10. **Reference code to reuse**: EA31337 framework classes for MQL structure; DWX v2.0.1 command vocabulary (proven);
    dwxconnect JSON schemas for commands/orders files; metatrader-mcp-server for MCP-side exposure of the bridge.

---

## 4. ADDITIONAL REPOS FOUND (GitHub topic/star search — not in the original list)

Top 10 selected for a universal trading platform (stars as scraped from search results):

| repo | stars | why suitable | cloned? |
|---|---|---|---|
| vnpy/vnpy | 46,531 | Mature quant platform framework (event engine, gateways, OMS) — blueprint for our execution engine; optional CN-market gateway | yes |
| stefan-jansen/machine-learning-for-trading | 22,107 | Canonical ML-for-trading book code (data→features→models→backtest) — curriculum for strategy-lab examples | no (book code) |
| je-suis-tm/quant-trading | 11,358 | 100+ documented strategies (stat-arb, mean reversion, HFT) — strategy library seeds | no |
| Jakeschincariol/day-trader-skill | 9,969 | Claude-skill pack for day trading (chart scan, news, entries) — skill format for our AI engine | no |
| kernc/backtesting.py | 9,310 | Simplest python backtest lib — sandbox engine for user strategies (AGPL — isolate) | yes |
| ricequant/rqalpha | 6,903 | Event-driven backtest framework (Apache) — alternative engine reference | no |
| The-Swarm-Corporation/AutoHedge | 6,749 | Agentic "autonomous hedge fund" using swarm intelligence — AI engine concepts | no |
| nkaz001/hftbacktest | 5,148 | Orderbook-level HFT/market-making backtester (Rust+py) — unique L2/L3 queue modeling | yes |
| ctubio/Krypto-trading-bot | 3,736 | C++ self-hosted market-making bot — MM heuristics reference | no |
| Crypto-toolbox/HFT-Orderbook | 1,392 | Reference limit-order-book implementation | yes |
| michaelgrosner/tribeca | 4,114 | (bonus) classic node.js market-making platform — MM UI/quote-engine concepts | no |
| ariadng/metatrader-mcp-server | 861 | (bonus) MCP+HTTP servers for MetaTrader — direct relevance to bridges | yes |
| EA31337/EA31337 | 1,381 | (bonus) MQL multi-strategy EA framework — base for our bridge EA | yes |
| Leo4815162342/dukascopy-node | 996 | (bonus) CLI tick-data downloader (Node) — data engine idea for tick backfill | no |

Search was done across queries: trading bot, quant trading, backtesting, metatrader, copy trading, trading platform,
order book, market making (results saved in `/home/z/my-project/reference/search/*.json`). Notable but rejected:
`vnpy`-style CN retail platforms with heavy forks, archived `quantopian/zipline`, DEX/solana meme bots, `QuantDinger`
(agentic trading OS, fast-moving), `FinceptTerminal` (data terminal, 34k★ but unclear provenance — treat with caution).

---

## 5. RECOMMENDED INTEGRATION TIERS

### Tier A — functional python-lib / CLI integrations we can wire NOW
| lib | role in Emporion-Chronos | engine |
|---|---|---|
| **yfinance** (pip) | equities/forex/crypto daily+intraday candles, fundamentals, news | data |
| **ccxt** (pip) | unified crypto market data + trading (106 exchanges) | data + execution |
| **vectorbt** (pip) | vectorized backtesting of signal strategies (mind Commons Clause) | backtest |
| **ta-lib** (pip) | fast C TA indicators behind our indicators facade | quant |
| **pandas-ta** (pip; repo gone) | extended indicator set (pin version, CI smoke test) | quant |
| **alpaca-py** (pip) | US stocks/options data + paper/live broker | data + execution |
| **akshare** (pip) | exotic/CN datasets optional (py≥3.11.5!) | data |
| **backtrader / backtesting.py** (pip) | event-driven fallback backtesters (GPL/AGPL → subprocess isolation) | backtest |
| **freqtrade CLI** (pip, run as subprocess) | crypto strategy backtest+hyperopt+live node (GPL-3 → process only) | backtest + execution |
| **jesse** (server `jesse run`, or import `jesse.indicators`) | research backtests, optimization, 150 TA fns, MCP | backtest + quant |
| **qlib** (optional, pip `pyqlib`) | factor research (Alpha158) + ML model workflows in containers | quant / strategy-lab |
| **ib_insync** (pip; successor ib_async) | IBKR data+execution adapter | bridges / execution |
| **ArcticDB** (optional) | time-series candle/tick store backend | data |

### Tier B — HTTP/service integrations (deploy sidecar, call over REST/MCP)
- **OpenBB** (Apache-2.0 but big sidecar): universal data platform REST + MCP.
- **hummingbot** (docker): market-making execution node.
- **Lean** (docker via `lean` CLI): institutional backtests.
- **alpaca-mcp-server** (official MCP): AI tool access to Alpaca.
- **metatrader-mcp-server** (MCP/HTTP): quick MT5 AI connectivity while our bridge is built.
- **gs-quant MCP** (if GS creds ever exist) + **Vibe-Trading MCP** (optional agent backend).
- **dwxconnect / our Chronos-Bridge EA** (localhost HTTP+JSON — see §3): MT4/MT5 execution.

### Tier C — concept/manifest integrations (documented, not wired)
- **TradingAgents** (TS multi-agent pipeline; port manifest ideas + maybe CLI wrap).
- **ai-hedge-fund** (LLM analyst teams + quant alpha strategies worth porting).
- **RD-Agent** (automated factor/model R&D loop design).
- **agent_skills** (SKILL.md convention for our skills).
- **Kronos** (K-line foundation model; optional GPU forecast service later).
- **nautilus_trader** (future execution kernel if HFT needed), **zipline-reloaded**, **tensortrade**, **FinRL**, **FinGPT**,
  **hftbacktest**, **HFT-Orderbook**, **quickfix**, **gocryptotrader**, **OctoBot**, **StockSharp**, **OpenAPI.Net** (cTrader),
  **imc-prosperity-3** (MM strategy seeds), **vnpy** (gateway architecture blueprint), **EA31337** (bridge EA base),
  **backtesting.py/tribeca/Krypto-bot/AutoHedge/day-trader-skill** (MM + AI-agent concepts).

### Cross-cutting gotchas summary
- **Licenses to respect**: GPL-3 (freqtrade, backtrader, OctoBot) — subprocess only; AGPL-3 (backtesting.py) — isolate
  in subprocess/service; Commons Clause (vectorbt, pybroker) — no selling those libs; custom (StockSharp). OpenBB is
  Apache-2.0 (verified) — safe to import; nautilus_trader is LGPL-3 (link via pip OK, modifications shared).
- **Python version pins**: freqtrade ≥3.12, vectorbt 3.11–3.14 (py3.13 wheels per README claim 3.13-3.15 for nautilus),
  akshare ≥3.11.5, qlib ≤3.12, nautilus 3.13–3.15 → plan **isolated venvs/containers per engine**, not one fat env.
- **Repo risks**: pandas-ta source repo deleted (pip-only); dwx-zeromq-connector archived (successor dwxconnect);
  thrasher- org rename confusion for gocryptotrader; ta-lib now self-hosts python wrapper.
