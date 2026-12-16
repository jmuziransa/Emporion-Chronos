# Assistance — reference repositories

> Plan §9 (borrowing guide), §10 (the LuxAlgo portfolio, Table 3), §47
> (venue-family accelerators, Table 23). These trees are pulled whole and
> vendored here as the code the build picks from. Licenses per directory are
> inventoried in `../THIRD-PARTY-NOTICES.md`. The two borrowing rules hold:
> GPL code is studied, never imported; MIT/Apache-2.0 code may be imported
> with attribution in the notices file. Pattern before code: re-implement
> inside our engines first; import only on a measured bottleneck.

## Vendored here (committed)

| Directory | Upstream | Why it's here |
| --- | --- | --- |
| `vela/` | LuxAlgo/vela (Apache-2.0 + NOTICE) | The charting engine — WebGL2 with canvas2d fallback, headless core, 70+ indicators, plugin SDK; runs in the sidecar and the browser |
| `PineTS/` | LuxAlgo/PineTS (AGPL-3.0, dual) | The Pine runtime — v5 solid, v6 experimental, 60+ ta functions, Strategy namespace, request.security; runs in Node/browser/Bun/Deno |
| `vela-pinets/` | LuxAlgo/vela-pinets (AGPL-3.0, dual) | Bridges Vela + PineTS (PineEngine in-process, PineWorkerEngine in a Web Worker); strategy fills paint as on-chart trade markers |
| `trade-journal/` | LuxAlgo/trade-journal (MIT) | 22-broker read-only sync, P&L calendar, R multiples, streaks, MAE/MFE, Edge Score radar — the journal's design reference |
| `edge-stats/` | LuxAlgo/edge-stats (MIT) | Conditional probabilities over own bars; Wilson 95% CIs with sample sizes — the honesty engine behind edge queries |
| `prop-firm-sim/` | LuxAlgo/prop-firm-sim (MIT) | Monte Carlo on prop-firm rulesets, 10k journeys/run, pass probability, EV, golden snapshots — the challenge simulator core |
| `whale-options/` | LuxAlgo/whale-options (MIT) | Options flow engine, print classification, decomposed flow scoring, GEX — wired dark until an options feed exists |
| `broker-sdk/` | LuxAlgo/broker-sdk (MIT) | Read-only normalized API over 23 brokers — the verified-venue table's reference |
| `trade-relay/` | LuxAlgo/trade-relay (MIT) | Self-hosted execution relay: webhook ingress, on-by-default risk rails, restart-surviving kill switch — the rail's design reference |
| `market-trackers/` | LuxAlgo/market-trackers (MIT, data CC0) | Pipeline for 18 public-record datasets (EDGAR, Senate eFD, COT, FOMC…), zod schemas, ~26 MCP tools |
| `tradelocker-python/` | TradeLocker/tradelocker-python (MIT) | Official TradeLocker REST wrapper — the adapter's client-layer reference |
| `OpenApiPy/` | spotware/OpenApiPy (MIT) | Official cTrader Python SDK — Protobuf shapes, OAuth flow, event subscriptions |
| `OpenAPI.Net/` | spotware/OpenAPI.Net (MIT) | cTrader .NET surface + QuickFIXn FIX 4.4 samples |
| `dxtrade-python-sdk/` | scotthooker/dxtrade-python-sdk (MIT) | Community DXtrade client — "documentation that compiles"; the adapter owns its client code |
| `hftbacktest/` | nkaz001/hftbacktest (MIT) | Queue-position and latency-aware market simulation for the HFT lane |
| `protobuf.js/` | protobufjs/protobuf.js (BSD-3) | cTrader Protobuf-over-TLS decoding in the sidecar without protoc |
| `ta-lib-python/` | ta-lib/ta-lib-python (BSD-2) | The reference indicator kernel behind Pine's `ta.*` |
| `quickfix/` | quickfix/quickfix (QuickFIX license) | FIX engine for cTrader's FIX 4.4 path |
| `freqtrade/` | freqtrade/freqtrade (MIT) | Strategy interface, parameter schema, dry-run/live separation, notification patterns |
| `vnpy/` | vnpy/vnpy (MIT) | Gateway abstraction, event engine naming, risk-studio composition |
| `TradingAgents/` | TauricResearch/TradingAgents (MIT) | The multi-agent committee pattern (bull/bear/risk auditor/synthesist) |
| `qlib/` | microsoft/qlib (Apache-2.0) | Factor expression engine, dataset versioning ideas |

## Pulled locally, not committed

| Directory | Upstream | Why not in git |
| --- | --- | --- |
| `market-trackers-data/` | LuxAlgo/market-trackers-data (CC0 1.0) | ~865 MB of regenerating daily dumps — fetched at runtime instead; see `market-trackers-data.md` (decision B2) |
| `mtapi/` | vdemydiuk/mtapi (MIT) | ~508 MB tree dominated by prebuilt Windows boost binaries; a fallback reference only (vendor-the-protocol rule). Excluded via `.gitignore` (decision B5) |

## Studied only (not cloned here)

- **backtrader** community forks (GPL) — fill/slippage/commission vocabulary, analyzer list; ideas only
- **hikyuu** (GPL, `fasion/hikyuu` moved upstream at pull time) — fast C++ indicator engine concept; ideas only
- **ccxt** (MIT) — installed from the registry when needed; its error taxonomy is the pattern for normalized rejections
- **PyTrader MT4/MT5 bridge** — ZeroMQ EA-to-Python bridge layout; vendor the protocol, not the code
- **homerun** — one-click setup posture (compose + seeded demo data)
- **TradeNote** — journal data model: tags, notes, sessions attached to trades
- **vectorbt** (Apache-2.0 + Commons Clause) and **backtesting.py** (AGPL-3.0) — named and excluded by license (§47)
