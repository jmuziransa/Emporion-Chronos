# Third-Party Notices

> Plan §9's borrowing rule and §47.4's build-manifest rule: name what is
> borrowed, from where, under which license, and with what caution. The build
> manifest is the machine-checkable inventory; CI fails on any dependency not
> listed here.

## Vendored in this repository

| Tree | Upstream | License | Role | Notice |
| --- | --- | --- | --- | --- |
| `assistance/vela` | LuxAlgo/vela | Apache-2.0 (NOTICE file applies) | Charting engine: WebGL2 + canvas2d fallback, headless core, 70+ indicators, plugin SDK | Vela watermark/equivalent credit required by upstream NOTICE |
| `assistance/PineTS` | LuxAlgo/PineTS | AGPL-3.0 (dual, commercial option) | Pine Script runtime: v5 solid / v6 experimental, 60+ ta functions, Strategy namespace, `request.security`, runs in Node/browser/Bun/Deno | Served unmodified from the sidecar behind a process boundary (Plan §11 Option B) |
| `assistance/vela-pinets` | LuxAlgo/vela-pinets | AGPL-3.0 (dual, commercial option) | Bridges Vela + PineTS: PineEngine in-process or PineWorkerEngine in a Web Worker; strategy fills paint as on-chart markers | Same boundary rule as PineTS |
| `assistance/trade-journal` | LuxAlgo/trade-journal | MIT | Journal patterns: 22-broker read-only sync, P&L calendar, R multiples, MAE/MFE, Edge Score radar | Borrowed pattern; journal features beyond P&L out of scope |
| `assistance/edge-stats` | LuxAlgo/edge-stats | MIT | Conditional probabilities over own bars; Wilson 95% CIs with sample sizes on every number | DuckDB local store pattern |
| `assistance/prop-firm-sim` | LuxAlgo/prop-firm-sim | MIT | Monte Carlo on prop-firm rulesets; pass probability, EV, golden snapshots | Extended with the rule library that drives automation attestations |
| `assistance/whale-options` | LuxAlgo/whale-options | MIT | Options flow engine: print classification, decomposed flow scoring, GEX | Needs a paid options feed or the synthetic tape; wired dark until a feed exists |
| `assistance/broker-sdk` | LuxAlgo/broker-sdk | MIT | Read-only normalized API over 23 brokers; user keys stay local; MCP companion | Reference for the venue table (Plan §18.2) |
| `assistance/trade-relay` | LuxAlgo/trade-relay | MIT | Self-hosted execution relay: webhook ingress, on-by-default risk rails, restart-surviving kill switch, single SQLite file | The relay's design reference (Plan §18.1); this platform's rail is its own implementation of the same contract |
| `assistance/market-trackers` | LuxAlgo/market-trackers | MIT (data CC0) | Pipeline for 18 public-record datasets: EDGAR, Senate eFD, House Clerk, USAspending, FINRA, COT, FOMC communications | zod schemas as source of truth; ~26 MCP tools |
| `assistance/market-trackers-data` | LuxAlgo/market-trackers-data | CC0 1.0 | Daily dumps of the above (JSON deltas, latest.json, Parquet siblings, RSS, manifest; no keys) | **Not vendored** (≈2 GB of regenerating data) — fetched at runtime, one URL per file. See `assistance/market-trackers-data.md` |
| `assistance/tradelocker-python` | TradeLocker/tradelocker-python | MIT | Official TradeLocker REST wrapper: JWT flow, account/instrument lookups, order calls — reference for the adapter's client layer | Pin the version and wrap it; never extend it in place |
| `assistance/OpenApiPy` | spotware/OpenApiPy | MIT | Official cTrader Python SDK: Protobuf message shapes, OAuth flow, event subscription model | Runs inside the adapter process (Twisted), never the core |
| `assistance/OpenAPI.Net` | spotware/OpenAPI.Net | MIT | cTrader .NET surface + QuickFIXn FIX 4.4 samples | Reference and samples, not a runtime dependency |
| `assistance/dxtrade-python-sdk` | scotthooker/dxtrade-python-sdk | MIT | Community DXtrade REST client: transport layer and endpoint map | 5 stars, one maintainer — treated as documentation that compiles; the adapter owns its client code |
| `assistance/hftbacktest` | nkaz001/hftbacktest | MIT | Queue-position and latency-aware market simulation for the HFT lane's research mode | Rust + Numba; an engine to embed behind the lane's API |
| `assistance/mtapi` | vdemydiuk/mtapi | MIT | C# MT4/MT5 bridge alternative; terminal-host architecture | Fallback if httpapi limits bite; vendor-the-protocol rule |
| `assistance/quickfix` | quickfix/quickfix | BSD-style (QuickFIX License) | FIX engine for cTrader's FIX 4.4 path and any FIX-speaking venue | License restricts using the name for derived products |
| `assistance/protobuf.js` | protobufjs/protobuf.js | BSD-3-Clause | cTrader's Protobuf-over-TLS messages decoded in the sidecar without a protoc build step | Keep the .proto schema vendored and versioned with the adapter |
| `assistance/ta-lib-python` | ta-lib/ta-lib-python | BSD-2-Clause | The indicator kernel behind Pine's `ta.*` where the in-house engine defers to the reference | C library dependency; ship in the container, pin the version |
| `assistance/freqtrade` | freqtrade/freqtrade | MIT | Strategy interface design: parameter schema, versioned hyperopts, dry-run vs live separation; notification patterns | Crypto-exchange focus; do not copy its exchange adapters |
| `assistance/vnpy` | vnpy/vnpy | MIT | Gateway abstraction over many brokers; event engine naming; risk-studio composition | Chinese-market defaults; heavy Qt UI — borrow backend only |
| `assistance/TradingAgents` | TauricResearch/TradingAgents | MIT | Multi-agent LLM debate architecture (bull/bear/risk auditor/synthesist) for research reports; the committee pattern | Research orchestration, not execution |
| `assistance/qlib` | microsoft/qlib | Apache-2.0 | Factor expression engine and dataset versioning ideas for the strategy repository | Institutional data pipeline assumptions; do not adopt its storage |
| `monitoring/worldmonitor` | koala73/worldmonitor (mirror: jmuziransa/worldmonitor) | AGPL-3.0 | Real-time global-intelligence dashboard — Monitoring embed + Market quotes via same-origin proxy | Adopted whole, unmodified, pinned at mirror commit `502a3b8` (v2.11.9, 10,850 files); served as its own process; updates are mirror re-syncs only (Plan §16.3, D52) |

## Installed and pinned from registries (not vendored)

| Package | License | Used for |
| --- | --- | --- |
| `fastapi`, `uvicorn`, `pydantic` | MIT | The Python core |
| `sqlalchemy` | MIT | The record layer (Postgres in prod, SQLite in tests) |
| `redis` / `fakeredis` | MIT / BSD-3 | Hot store client / test double |
| `duckdb` | MIT | Analyst federation over Parquet |
| `pyarrow` | Apache-2.0 | Parquet archive writes |
| `pyjwt` | MIT | Session/certificate signing |
| `passlib` / `bcrypt` | BSD / Apache-2.0 | Password hashing |
| `cryptography` | Apache-2.0 OR BSD-3-Clause | The vault's envelope encryption (Fernet: AES-CBC + HMAC-SHA256), §56 |
| `httpx` | BSD-3 | HTTP client (adapter transport, tests) |
| `sse-starlette` | BSD-3 | Copier log live tail, alerts |
| `numpy` | BSD-3 | Backtest/optimizer math |
| `pydantic-settings` | MIT | Environment-driven settings (`EMPORION_*`) |
| `python-multipart` | Apache-2.0 | Multipart form parsing for the API's upload routes |
| `email-validator` | Unlicense (public domain) | Email-format validation on signup/login |
| `websockets` | BSD-3-Clause | The WebSocket implementation uvicorn needs for the MT5 bridge (§15); without it the bridge route accepts nothing |
| `MetaTrader5` (PyPI) | MIT | Terminal-attached bridge side; Windows machines only, never in the core |

### Test and lint tooling (development only)

Named here for the same reason as the runtime packages: `scripts/check_manifest.py`
inventories `requirements-dev.txt` too, so a tool that runs inside CI has a row.

| Package | License | Used for |
| --- | --- | --- |
| `pytest` | MIT | The suite |
| `pytest-asyncio` | Apache-2.0 | The async tests (streams, the bridge) |
| `ruff` | MIT | The lint gate |

### The terminal (npm, pinned by `frontend/package-lock.json`)

| Package | License | Used for |
| --- | --- | --- |
| `next` | MIT | The terminal's app shell, routing and build |
| `react`, `react-dom` | MIT | The terminal's components |
| `typescript` | Apache-2.0 | Types across the terminal |
| `@types/node` | MIT (DefinitelyTyped) | Node typings for the build |
| `@types/react`, `@types/react-dom` | MIT (DefinitelyTyped) | React typings |

## Studied only — no code imported

| Project | License | What was borrowed |
| --- | --- | --- |
| backtrader (community forks) | GPL (variants) | Backtest fill/slippage/commission vocabulary; analyzer list (Sharpe, drawdown, SQN) — ideas only, or pin an MIT-fork lineage |
| hikyuu | GPL | Fast C++ indicator engine concept — ideas only |
| ccxt | MIT | Normalized per-exchange error taxonomy as the pattern for the relay's normalized rejections; not a runtime dependency here |
| PyTrader MT4/MT5 bridge | (varies) | ZeroMQ EA-to-Python bridge layout — vendor the protocol, not the code |
| homerun | (varies) | One-click setup posture: compose file + seeded demo data for onboarding |
| TradeNote | (varies) | Trade journaling data model: tags, notes, sessions attached to trades |
| vectorbt | Apache-2.0 + Commons Clause | **NOT used** — fair-code, not OSI; the license forbids selling as a product/service |
| backtesting.py | AGPL-3.0 | **NOT used as a dependency** — its plot/stats vocabulary informed the tester report's design only |
| pandas-ta | Unconfirmed | **NOT used** — license cannot be read from source; revisit if pandas-ta.dev publishes one |

## License decision tree (Plan §47.1)

1. Permissive (MIT/BSD/Apache-2.0 without rider) → use directly, pin, record
   in the manifest.
2. Permissive + Commons-Clause-style restriction on selling → no dependency;
   borrow ideas only.
3. GPL/AGPL → no copyleft code in the runtime; ideas and vocabulary only —
   the two recorded exceptions are the sidecar boundary (§11 Option B) and
   WorldMonitor (D52), each with its conditions.
4. Unconfirmed → treat as proprietary: read as documentation, write our own.

There is no fifth branch; anything ambiguous lands in branch 4.
