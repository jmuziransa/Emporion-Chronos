"""Adapter registry — every third-party repo integration, one catalog.

Facts (licenses, install, integration type, gotchas) are sourced from
``reference/INTEGRATION-MATRIX.md`` (verified against cloned sources — not
from memory).  Status semantics:

* ``built_in``   — works in Emporion-Chronos right now (possibly via a
                   built-in fallback: data-engine synthetic feed, ccxt crypto
                   broker, sklearn models, our own Chronos Bridge).
* ``optional``   — ``pip install <pkg>`` activates it inside this backend.
* ``sidecar``    — run as an external HTTP/MCP/docker service; we call it.
* ``documented`` — concepts/plan only, not wired (yet).

UI rule: never render the strings "mt5-" / "mt4-" — display names only.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class AdapterSpec:
    id: str
    title: str
    repo: str
    category: str          # data | backtest | quant | execution | ai | bridge | platform
    integration: str       # python-lib | cli-subprocess | http-service | mcp | concepts
    status: str            # built_in | optional | sidecar | documented
    capabilities: list[str] = field(default_factory=list)
    install: str = ""
    config_schema: dict = field(default_factory=dict)
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _spec(*args, **kwargs) -> AdapterSpec:
    return AdapterSpec(*args, **kwargs)


ADAPTERS: list[AdapterSpec] = [
    # ------------------------------------------------------------- data (P0/P1)
    _spec(
        "yfinance", "yfinance", "ranaroussi/yfinance", "data", "python-lib",
        "built_in",
        ["daily+intraday candles", "fundamentals", "news", "options chains"],
        "pip install yfinance",
        {"period": "1y", "interval": "1h"},
        "Data-engine feed (yfinance-feed). Unofficial Yahoo API — rate-limited; "
        "intraday limited to the last 60 days; Apache-2.0. The data engine "
        "falls back to its deterministic synthetic generator when the package "
        "is absent, so the platform works offline.",
    ),
    _spec(
        "ccxt", "ccxt", "ccxt/ccxt", "data", "python-lib", "built_in",
        ["unified crypto market data", "crypto trading", "106 exchanges"],
        "pip install ccxt",
        {"exchange": "binance", "apiKey": "", "secret": "", "sandbox": True},
        "Powers the Crypto Exchange broker (crypto.py) + ccxt_bridge adapter. "
        "MIT; rate limiting built-in; symbol format 'BTC/USDT'; sandbox flag "
        "routes to exchange testnets.",
    ),
    _spec(
        "openbb", "OpenBB", "OpenBB-finance/OpenBB", "data", "http-service",
        "sidecar",
        ["100+ data providers", "equity fundamentals", "economy", "news", "REST+MCP"],
        "deploy OpenBB Platform as a sidecar; set EMPORION_OPENBB_URL",
        {"url": "http://localhost:8000"},
        "Apache-2.0 (verified) — safe to call freely. Each provider needs its "
        "own creds (some paid). Deploy as a sidecar to keep our process tree "
        "clean; openbb_client.get(path) maps responses into our schema.",
    ),
    _spec(
        "akshare", "akshare", "akfamily/akshare", "data", "python-lib",
        "optional",
        ["CN market data", "futures", "macro series"],
        "pip install akshare",
        {},
        "MIT but requires-python >=3.11.5 (strict pin) and scrapes many sites "
        "(fragile); mostly China-focused. Optional source for exotic datasets.",
    ),
    _spec(
        "arcticdb", "ArcticDB", "man-group/ArcticDB", "data", "python-lib",
        "optional",
        ["versioned time-series store", "LMDB/S3 backends", "fast slicing"],
        "pip install arcticdb",
        {"uri": "lmdb:///tmp/emporion-arctic"},
        "Apache-2.0; candidate OHLCV/tick store backend behind the data-engine "
        "repository interface (versioned writes, dedup on append). arcticdb_store "
        "module provides write/read wrappers. Heavier than parquet.",
    ),
    # ---------------------------------------------------------- backtest (P0/P1)
    _spec(
        "vectorbt", "vectorbt", "polakowo/vectorbt", "backtest", "python-lib",
        "optional",
        ["vectorized backtests", "param-grid sweeps", "signals+orders API"],
        "pip install vectorbt",
        {"init_cash": 100000, "fees": 0.0, "slippage": 0.0},
        "Apache-2.0 + Commons Clause (cannot sell the lib itself; internal use "
        "fine). v1.2.2 pulls vectorbt-rust wheels + numba — first-call JIT "
        "warmup; py>=3.11. vectorbt_runner.sweep() maps our grids onto "
        "Portfolio.from_signals; our pure-pandas vectorized core works without it.",
    ),
    _spec(
        "freqtrade", "freqtrade", "freqtrade/freqtrade", "backtest",
        "cli-subprocess", "optional",
        ["crypto backtests", "hyperopt", "live bot", "REST api_server"],
        "pip install freqtrade (GPL-3 — subprocess only, never import)",
        {"freqtrade_bin": "freqtrade", "config": {}, "strategy": "StrategyClass"},
        "GPL-3: run as a separate process. py>=3.12. freqtrade_runner writes a "
        "JSON config to a tmpdir and invokes `freqtrade backtesting`, parsing "
        "the exported artifacts. Exchange layer is ccxt (consistent with ours).",
    ),
    _spec(
        "jesse", "jesse", "jesse-ai/jesse", "backtest", "http-service",
        "sidecar",
        ["research backtests", "optimization", "175 TA indicators", "MCP server"],
        "pip install jesse && jesse run  (needs Redis + Postgres for full stack)",
        {"url": "http://localhost:8000", "jesse_bin": "jesse"},
        "MIT core; live trading requires the paid jesse-live plugin. Full stack "
        "needs Redis + Postgres/Timescale. jesse_runner (CLI) + optional HTTP "
        "mode via its backtest controller; built-in MCP server for AI tooling.",
    ),
    _spec(
        "backtrader", "backtrader", "mementum/backtrader", "backtest",
        "python-lib", "optional",
        ["event-driven backtests", "~130 indicators", "analyzers"],
        "pip install backtrader (GPL-3 — subprocess isolation recommended)",
        {"cerebro_script": "path/to/script.py"},
        "GPL-3 (safe route: subprocess — backtrader_runner does exactly that). "
        "Unmaintained since ~2023 but stable; py<3.13 era.",
    ),
    _spec(
        "backtesting-py", "backtesting.py", "kernc/backtesting.py", "backtest",
        "python-lib", "optional",
        ["quick single-asset backtests", ".optimize()"],
        "pip install backtesting.py",
        {},
        "AGPL-3.0! Do NOT import into the main codebase if we ship SaaS — "
        "isolate in subprocess/service. Single-asset per Backtest instance.",
    ),
    _spec(
        "zipline-reloaded", "zipline-reloaded", "stefan-jansen/zipline-reloaded",
        "backtest", "python-lib", "documented",
        ["pipeline API (factors/filters)", "bundle ingestion"],
        "pip install zipline-reloaded",
        {},
        "Apache-2.0, maintained by stefan-jansen. Daily-bar focused; py 3.9-3.12. "
        "Mostly superseded by qlib for our factor research (see zipline_notes).",
    ),
    _spec(
        "lean", "QuantConnect Lean", "QuantConnect/Lean", "backtest",
        "cli-subprocess", "sidecar",
        ["institutional backtests", "~40 brokerages", "C#/Python algorithms"],
        "pip install lean  (drives docker images)",
        {"lean_cli_path": "lean", "project": "MyProject"},
        "Apache-2.0; C# monolith via the `lean` CLI in docker. Huge memory for "
        "full US equity data. P2 — we already have vectorbt+freqtrade+jesse. "
        "lean_client.run() wraps `lean backtest` and parses JSON artifacts.",
    ),
    _spec(
        "hftbacktest", "hftbacktest", "nkaz001/hftbacktest", "backtest",
        "python-lib", "documented",
        ["L2/L3 orderbook backtests", "queue-position modeling", "latency models"],
        "pip install py-hftbacktest",
        {},
        "MIT (verified). Rust core + python bindings; own .npz data format "
        "needs conversion. Complements vectorbt (which has no orderbook).",
    ),
    # ------------------------------------------------------------- quant (P0/P1)
    _spec(
        "talib", "ta-lib", "ta-lib/ta-lib", "quant", "python-lib", "optional",
        ["fast C TA functions", "pattern recognition (CDL*)"],
        "pip install ta-lib (wheels bundle the C lib since 0.6.x)",
        {},
        "BSD-style. Array-in/array-out (no pandas index preservation — wrapped "
        "by our indicators facade). talib_indicators tries `ta` then `pandas_ta` "
        "then ta-lib when present.",
    ),
    _spec(
        "pandas-ta", "pandas-ta", "twopirllc/pandas-ta (deleted from GitHub)",
        "quant", "python-lib", "optional",
        ["150+ TA indicators", "Strategy indicator groups"],
        "pip install pandas-ta  (pin the version)",
        {},
        "SUPPLY-CHAIN RISK: the GitHub repo was deleted (404) — PyPI package "
        "0.4.71b0 still published, requires-python >=3.12. No source repo to "
        "audit; keep as pinned dependency with CI smoke tests, or prefer ta-lib.",
    ),
    _spec(
        "qlib", "qlib", "microsoft/qlib", "quant", "python-lib", "optional",
        ["Alpha158/360 factor sets", "LGBM/GRU models", "qrun workflows"],
        "pip install pyqlib  (py<=3.12)",
        {"data_dir": "~/.qlib/qlib_data/cn_data"},
        "MIT; heavy — needs candle dump to qlib bin format (dump_bin.py); "
        "Windows build painful (use Linux/WSL). qlib_runner.run_factor_research "
        "lazy-imports qlib and returns a structured not-installed result.",
    ),
    _spec(
        "sklearn", "scikit-learn models", "scikit-learn/scikit-learn", "quant",
        "python-lib", "built_in",
        ["direction classifiers", "walk-forward training", "feature importances"],
        "already installed (requirements.txt)",
        {"model": "GradientBoostingClassifier", "horizon": 12},
        "sklearn IS part of the base install — sklearn_models.train_predict "
        "actually runs today (mirrors the quant engine ml module: features from "
        "factors, labels = forward-return sign, walk-forward split).",
    ),
    _spec(
        "pybroker", "pybroker", "edtechre/pybroker", "quant", "python-lib",
        "optional",
        ["ML-in-the-loop backtests", "TA + portfolio stats"],
        "pip install pybroker",
        {},
        "Commons Clause license (internal use OK, cannot sell). py>=3.10; "
        "smaller community. Optional engine for ML-driven strategies.",
    ),
    _spec(
        "finrl", "FinRL", "AI4Finance-Foundation/FinRL", "quant", "concepts",
        "documented",
        ["deep-RL trading agents (PPO/A2C/DDPG)", "train/test pipelines"],
        "pip install finrl  (heavy: torch + ElegantRL/stable-baselines3)",
        {},
        "MIT. Concepts for ai-engine 'RL trader' experiments — no torch in our "
        "stack; see finrl_notes for the sandbox plan.",
    ),
    _spec(
        "tensortrade", "tensortrade", "tensortrade-org/tensortrade", "quant",
        "concepts", "documented",
        ["composable RL trading environments"],
        "pip install tensortrade",
        {},
        "Apache-2.0 but stale (py<=3.9 era, last real activity years ago) — "
        "concepts only.",
    ),
    _spec(
        "hft-orderbook", "HFT-Orderbook", "Crypto-toolbox/HFT-Orderbook",
        "quant", "concepts", "documented",
        ["limit-order-book reference implementation (C + ctypes)"],
        "",
        {},
        "Reference implementation (price-tree / red-black tree) for a simulated "
        "matching engine if our backtest engine ever needs depth.",
    ),
    _spec(
        "imc-prosperity-3", "IMC Prosperity 3", "TimoDiehm/imc-prosperity-3",
        "quant", "concepts", "documented",
        ["market-making heuristics", "inventory skew", "mm-penalty detection"],
        "",
        {},
        "Competition writeup + per-round strategies. Copy the fair-value + "
        "inventory-skew market-making heuristics as strategy-lab seeds "
        "(prosperity_notes). Game-specific, educational.",
    ),
    # --------------------------------------------------------- execution / brokers
    _spec(
        "alpaca-py", "alpaca-py", "alpacahq/alpaca-py", "execution",
        "python-lib", "optional",
        ["US stocks/options/crypto data", "paper+live broker"],
        "pip install alpaca-py",
        {"key_id": "", "secret_key": "", "base_url": "https://paper-api.alpaca.markets"},
        "Apache-2.0. The Alpaca broker adapter (brokers/alpaca.py) uses raw REST "
        "via httpx so it works WITHOUT the SDK; alpaca_client.AlpacaREST wraps "
        "the same endpoints and can switch to alpaca-py objects when installed. "
        "Free-tier data limits; paper endpoint is the default.",
    ),
    _spec(
        "alpaca-mcp-server", "alpaca-mcp-server", "alpacahq/alpaca-mcp-server",
        "ai", "mcp", "sidecar",
        ["MCP toolsets: market data / trading / account"],
        "pip install alpaca-mcp-server (needs APCA_API_KEY_ID/SECRET)",
        {"transport": "stdio|http", "base_url": "https://paper-api.alpaca.markets"},
        "Official Alpaca MCP server (MIT, v2.4.x). Peer of our own MCP gateway — "
        "our AI engine can call its tools; also the packaging template we "
        "followed. Docker + helm charts included.",
    ),
    _spec(
        "ib-insync", "ib_insync", "erdewit/ib_insync", "execution", "python-lib",
        "optional",
        ["IBKR TWS/IB Gateway API", "positions+orders+market data", "async events"],
        "pip install ib_insync  (community successor: pip install ib_async)",
        {"host": "127.0.0.1", "port": 7497, "client_id": 1},
        "BSD-2; repo in maintenance — community fork `ib_async` is the successor. "
        "Needs a running TWS/Gateway process; paper port 7497, live 7496. "
        "brokers/ibkr.py + ib_insync_client wrap it (lazy import).",
    ),
    _spec(
        "hummingbot", "hummingbot", "hummingbot/hummingbot", "execution",
        "http-service", "sidecar",
        ["market-making strategies", "30+ CEX/DEX connectors"],
        "docker (docker-first deployment); set EMPORION_HUMMINGBOT_URL",
        {"url": "http://localhost:8000"},
        "Apache-2.0; Cython core — build from source is slow, use docker images. "
        "Complex deployment (config per bot instance, backend-api in a separate "
        "repo). hummingbot_client.status()/get() probe the instance.",
    ),
    _spec(
        "quickfix", "QuickFIX", "quickfix/quickfix", "execution", "concepts",
        "documented",
        ["FIX 4.0-5.0SP2 engine", "SWIG python bindings"],
        "pip install quickfix  (wheels exist; C++ compile otherwise)",
        {"sessions": "*.cfg"},
        "QuickFIX license (permissive MIT-like with attribution). Future FIX-broker "
        "connectivity: wrap SocketInitiator + Application in an execution-engine "
        "adapter (quickfix_notes has the gateway plan).",
    ),
    _spec(
        "nautilus-trader", "nautilus_trader", "nautechsystems/nautilus_trader",
        "execution", "concepts", "documented",
        ["event-driven Rust+Python core", "nanosecond timestamps", "many adapters"],
        "pip install nautilus_trader  (py 3.13-3.15!)",
        {},
        "LGPL-3.0. Python 3.13+ requirement forces a dedicated venv/container. "
        "Candidate future execution kernel for HFT-grade needs.",
    ),
    _spec(
        "gocryptotrader", "GoCryptoTrader", "thrasher-/gocryptotrader",
        "execution", "concepts", "documented",
        ["Go multi-exchange bot", "websocket manager", "cron scheduler"],
        "go install / release binary",
        {},
        "MIT, active. Go binary — not embeddable in Python; its exchange-"
        "normalizer + websocket orderbook handling are study material.",
    ),
    # ----------------------------------------------------------------- ai (P1/P2)
    _spec(
        "tradingagents", "TradingAgents", "TauricResearch/TradingAgents", "ai",
        "concepts", "documented",
        ["multi-agent LLM trading research", "analyst->debate->trader pipeline"],
        "npm i -g tradingagents  (Node>=22 — the repo is TypeScript now)",
        {"llm": "openai|anthropic|google|openrouter|deepseek"},
        "v1.0.1 is a TS rewrite (npm bin `tradingagents`, headless mode) — NOT a "
        "Python lib anymore. Plan: CLI subprocess with JSON in/out, or our own "
        "HTTP wrapper. Apache-2.0; needs LLM API keys. tradingagents_adapter.SPEC.",
    ),
    _spec(
        "ai-hedge-fund", "ai-hedge-fund", "virattt/ai-hedge-fund", "ai",
        "concepts", "documented",
        ["LLM investor agents", "quant alpha strategies", "TUI backtests"],
        "pipx/poetry install; `aihf` CLI",
        {"llm": "anthropic|openai|deepseek|gemini|xai"},
        "MIT, educational. Not designed as an embeddable library — copy the pure "
        "pandas/numpy `strategies/*` alpha functions into our quant engine; run "
        "the agent pipeline as a CLI subprocess (ai_hedge_fund_adapter.SPEC).",
    ),
    _spec(
        "vibe-trading", "Vibe-Trading", "HKUDS/Vibe-Trading", "ai", "mcp",
        "sidecar",
        ["agentic trading product", "MCP server", "skill packs"],
        "pip install vibe-trading  (entry: vibe-trading-mcp)",
        {"transport": "stdio|http"},
        "Apache-2.0 but a heavy multi-component product (179MB clone: agent + "
        "frontend + desktop + zimaos). More a competitor/reference — consume its "
        "MCP server as one optional agent backend (vibe_trading_adapter.SPEC).",
    ),
    _spec(
        "rd-agent", "RD-Agent", "microsoft/RD-Agent", "ai", "concepts",
        "documented",
        ["LLM R&D automation", "quant factor/model loops (with qlib)"],
        "pip install rdagent  (typer CLI + web UI)",
        {"llm": "...", "docker": True},
        "MIT; needs LLM keys + docker for the full loop. Its quant factor-loop "
        "(Spec->FactorGen->Backtest->Analysis) is the blueprint for our AI "
        "strategy-lab pipeline (rd_agent_adapter.SPEC).",
    ),
    _spec(
        "agent-skills", "agent_skills", "janestreet/agent_skills", "ai",
        "concepts", "documented",
        ["SKILL.md prompt-skill convention"],
        "nothing — adopt the format",
        {"skills_dir": "app/data/skills"},
        "Jane Street's agent-skill format: a directory with a SKILL.md of "
        "instructions. We adopt the convention for AI-engine personas "
        "(agent_skills_adapter.SPEC describes the importer).",
    ),
    _spec(
        "kronos", "Kronos", "shiyu-coder/Kronos", "ai", "concepts", "documented",
        ["K-line foundation model", "future-path forecasting"],
        "weights from HuggingFace (Kronos-Prediction); torch>=2.0",
        {"weights": "neonkronos/Kronos-Prediction"},
        "MIT. GPU strongly recommended — plan: isolated GPU worker (REST) that "
        "takes normalized OHLCV windows and returns predicted paths "
        "(kronos_notes.SPEC). Chinese-market examples included.",
    ),
    _spec(
        "fingpt", "FinGPT", "AI4Finance-Foundation/FinGPT", "ai", "concepts",
        "documented",
        ["financial LLM finetuning (LoRA)"],
        "reference notebooks (heavy GPU)",
        {},
        "MIT. Concepts only — if we ever want a sentiment LLM, this is the "
        "reference architecture.",
    ),
    _spec(
        "gs-quant", "gs-quant", "goldmansachs/gs-quant", "quant", "concepts",
        "documented",
        ["risk/analytics API", "timeseries algebra", "built-in MCP server"],
        "pip install gs-quant  (needs GS Marquee client id/secret)",
        {"client_id": "", "client_secret": ""},
        "Apache-2.0 but auth-gated — no data without a GS Marquee account. "
        "Excellent timeseries/instrument API design + their MCP packaging "
        "pattern is our template (gsquant_examples.SPEC).",
    ),
    # --------------------------------------------------------------- bridges
    _spec(
        "dwxconnect", "DWX Connect", "darwinex/dwxconnect", "bridge",
        "concepts", "built_in",
        ["MT4/MT5 file-based bridge reference", "JSON command schema"],
        "",
        {},
        "Active successor of the archived dwx-zeromq-connector (JSON file "
        "exchange). We superseded it with our own Chronos Bridge (localhost "
        "HTTP+JSON, auth token, request IDs, dedup, UTC) — dwx_compat.py has "
        "the full DWX->Chronos migration table.",
    ),
    _spec(
        "dwx-zeromq", "DWX ZeroMQ Connector", "darwinex/dwx-zeromq-connector",
        "bridge", "concepts", "documented",
        ["MT4 EA + ZeroMQ protocol reference"],
        "",
        {},
        "ARCHIVED (v2.0.1, BSD-3). Its command vocabulary (TRADE;ACTION;... "
        "semicolon frames, PUSH/PULL/PUB sockets) is the proven protocol "
        "reference our bridge improves on — see the design notes in "
        "docs/ARCHITECTURE-V3.md section 4.",
    ),
    _spec(
        "openapi-net", "OpenAPI.Net (cTrader)", "spotware/OpenAPI.Net",
        "bridge", "concepts", "documented",
        ["cTrader Open API .NET client (Rx)", "ProtoO* protobuf messages"],
        "dotnet (C# solution)",
        {},
        "MIT, C# — direct reuse awkward for a python backend. Our cTrader "
        "adapter (brokers/ctrader.py) documents the gRPC/proto endpoints; "
        "spotware/openapi-samples is 404 (deleted) — this repo is the reference.",
    ),
    _spec(
        "metatrader-mcp-server", "metatrader-mcp-server",
        "ariadng/metatrader-mcp-server", "bridge", "mcp", "sidecar",
        ["MCP server driving an MT5 terminal", "HTTP server variant"],
        "pip install metatrader-mcp-server  (needs MT5 terminal + Python on the same box)",
        {"transport": "stdio|http"},
        "Community project (not official). Alternative MT5 connectivity while "
        "our Chronos Bridge matures; MCP for AI-driven trades + a claude-skill "
        "directory (SKILL.md). Listed in mcp_catalog.",
    ),
    _spec(
        "ea31337", "EA31337", "EA31337/EA31337", "bridge", "concepts",
        "documented",
        ["MQL multi-strategy EA framework", "settings persistence"],
        "",
        {},
        "Apache-2.0. Best open MQL framework to build OUR bridge EA on top of "
        "(class wrappers + multi-instance management). MQL5 version lags the "
        "MQL4 one.",
    ),
    # -------------------------------------------------------------- platforms
    _spec(
        "vnpy", "vnpy", "vnpy/vnpy", "platform", "concepts", "documented",
        ["event engine", "gateway abstraction", "CN-market ecosystem"],
        "pip install vnpy  (gateways are separate vnpy_* repos)",
        {},
        "MIT. Its event-engine + gateway abstraction is the cleanest blueprint "
        "for our execution engine's broker-gateway layer (vnpy_notes). Docs "
        "mostly Chinese; Windows-first history (Linux OK now).",
    ),
    _spec(
        "octobot", "OctoBot", "Drakkar-Software/OctoBot", "platform",
        "concepts", "documented",
        ["web-UI trading bot", "evaluators/strategies", "tentacles plugins"],
        "",
        {},
        "GPL-3; heavy web UI. The tentacles plugin pattern informs our strategy "
        "registry (octobot_notes).",
    ),
    _spec(
        "stocksharp", "StockSharp", "StockSharp/StockSharp", "platform",
        "concepts", "documented",
        ["full C# trading platform", "~40 connectors", "designer GUI"],
        "",
        {},
        "Custom 'StockSharp Custom License' — verify redistribution terms before "
        "any use. Connector matrix + designer are UX reference material "
        "(stocksharp_notes).",
    ),
    _spec(
        "emporion-chronos-mcp", "Emporion-Chronos MCP", "this repo", "ai",
        "mcp", "built_in",
        ["MCP tool gateway over the EngineHub", "8 tools", "auth via API key"],
        "bundled — /api/v1/ai/mcp",
        {"url": "/api/v1/ai/mcp"},
        "OUR OWN MCP server: tools list_accounts, get_portfolio, read_market, "
        "run_backtest, place_paper_order, list_strategies, get_risk_state, "
        "send_alert — executed against the hub (see ai engine mcp.py).",
    ),
]

_BY_ID: dict[str, AdapterSpec] = {a.id: a for a in ADAPTERS}


def all_adapters() -> list[dict]:
    """Registry listing for the API (stable order, JSON-safe)."""
    return [a.to_dict() for a in ADAPTERS]


def get(adapter_id: str) -> dict | None:
    spec = _BY_ID.get(adapter_id)
    return spec.to_dict() if spec else None
