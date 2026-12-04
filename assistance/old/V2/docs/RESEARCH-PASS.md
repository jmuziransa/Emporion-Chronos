# Emporion-Chronos — Research Pass (v3.2)

Compiled 2026-11-30. Sources: GitHub repository search across ~20 category queries
(trading bots, copiers, MetaTrader bridges, quant frameworks, journals, terminals,
agent platforms, charting libraries), the TradersConnect application bundle and
public documentation, and platform feature pages (cTrader, TradeLocker, MetaQuotes,
prop-firm tooling). All findings below are used as *feature concepts and design
inspiration only* — every line of Emporion-Chronos code is our own original
implementation.

---

## 1. TradersConnect reverse-engineering summary

Method: the app at app.tradersconnect.com is a webpack React SPA; all 81 lazy
chunks were fetched and statically analyzed with REA (`rea-agents` 6.10.1,
`analyze-javascript-application`), plus the public docs site and marketing pages.
Feature model extracted (concepts, not code):

**App map:** /dashboard (+ /dashboard/analytics), /accounts (+ reconnect,
ct-reauth, tradovate OAuth), /trade-copier (copier-settings, copier-logs,
templates, rooms), /ea-connect (fleet, deploy), /ai-connect (MCP AI trading,
docs), /analyzer (portfolio, performance, analysis-hub), /tools (market-news,
economic-calendar, sentiments), /account-settings (billing, subscriptions,
payment-methods), /feature-requests, /welcome, /pricing.

**Copier feature model:**
- Three-state status: Enabled / Disabled-Monitor-Existing (no new copies, keeps
  closing existing legs) / Disabled — at master and slave level.
- Risk types: fixed lot, lot multiplier (percentage-based, 100% = 1:1), balance
  multiplier, balance percentage; lot refining/clamping to broker min/max/step.
- SL/TP copying toggles (fallback semantics: master close always propagates).
- Copy pending orders toggle; reverse trades.
- Filters: symbol include/exclude, magic-number filters, order-comment filters,
  min/max lot filters.
- Symbol mapping: automatic on forex + manual advanced mapping screen for
  indices/stocks (brokers use different names, e.g. DE40 vs GER40).
- Per-symbol overrides: every copier option can be overridden per symbol.
- Trading hours: per-day-of-week windows in user timezone; trades outside are
  ignored.
- Pause copier: quick durations or custom hours/minutes; master pause cascades
  to slaves.
- Copier logs page; copier templates; copy-trading "rooms" with members.
- Account sharing (planned there): grant another user scoped control of an
  account without sharing credentials, revocable, with data-scope choices.
- Analyzer add-on: ROI, win rate, drawdown series, heatmaps, "performance
  certificates".
- EA Connect: hosted EA fleet, dedicated environment (unique IP/machine).
- AI Connect: MCP-based AI trading control.
- Billing: per-account monthly plans, add-ons, billing cycles with discounts.

**What we already had at v3.1:** all five risk types (plus risk_percent which
they lack), copy SL/TP/pending, reverse, min/max lot, deviation, symbol
map/filter (include/exclude), auto suffix-normalised symbol mapping, trading
hours, custom comment/magic, copy expiry, strict close, equity guard, group
copiers (rooms equivalent), copier logs, partial-close mirroring, loop
protection, plan limits, 20-30ms-class execution design.

**Gaps this pass closes (v3.2):** monitor-existing mode, timed pause with
auto-resume, per-symbol overrides, magic + comment filters, copy delay window,
copier templates, account sharing, performance certificates, feature-request
board with voting.

## 2. Repository catalog (100+)

Star counts as observed 2026-11-30 (approximate for knowledge-sourced entries).

### A. Strategy / quant frameworks
| Repo | Stars | What we take from it |
|---|---|---|
| microsoft/qlib | ~28k | factor mining, IC analysis, model zoo (already integrated) |
| ricequant/rqalpha | 6.9k | pluggable mod-based event loop design |
| fasiondog/hikyuu | 3.8k | C++/Python strategy R&D loop, fast backtest |
| edtechre/pybroker | 3.7k | ML-first strategy API (train→trade in one object) |
| coding-kitties/investing-algorithm-framework | 2.3k | strategy-as-service packaging (name, params, deploy) |
| Lumiwealth/lumibot | 2.3k | 12-broker unification incl. options/forex/prediction markets |
| ivopetiz/algotrading | 1.7k | clean crypto event-loop reference |
| whchien/ai-trader | 1.1k | backtrader + MCP server pattern |
| amor71/LiuAlgoTrader | 917 | streaming-first architecture |
| gbeced/basana | 877 | asyncio event-driven core (matches our design) |
| QuantConnect/Lean | ~11k | C#/Python engine + CLI (integrated) |
| nautechsystems/nautilus_trader | ~8k | Rust core, nanosecond backtests (integrated) |
| polakowo/vectorbt | ~4.7k | vectorized grid backtests (integrated) |
| backtrader | ~16k | classic event-driven API, community strategies |
| quantopian/zipline | ~18k | pipeline/factor API concepts |
| jesse-ai/jesse | 8.8k | study-driven hyperresearch UX |
| microsoft/RD-Agent | ~8k | automated factor/strategy R&D (integrated) |
| TauricResearch/TradingAgents | 124k | multi-agent research committee (integrated) |
| HKUDS/Vibe-Trading | 39k | personal trading agent + MCP (integrated) |
| virattt/ai-hedge-fund | ~40k | investor agents, NAV ledger, kill switch (integrated) |
| hsliuping/TradingAgents-CN | 33k | CN-market data-source adapters pattern |
| OpenByteInc/QuantDinger | 14k | self-hosted agentic trading OS scope reference |
| simonlin1212/TradingAgents-astock | 4.1k | regional adaptation pattern |
| wquguru/nof0 | 2.8k | LLM trading arena / A-B comparison of agents |
| kyky2347/ALTA | 1.1k | evidence-first research + shadow trading |
| pipiku915/FinMem-LLM-StockTrading | 972 | layered agent memory design |
| KylinMountain/TradingAgents-AShare | 916 | multi-agent debate visualization |
| LLMQuant/awesome-trading-agents | 1.0k | curated agent/MCP inventory |
| ZhangJinHaHaHa/AgentLens | 1.0k | agent marketplace + trust model |
| merovinh/best-of-algorithmic-trading | 1.0k | catalog cross-check |
| joelowj/awesome-algorithmic-trading | 1.0k | catalog cross-check |

### B. Copy trading / copiers / bridges
| Repo | Stars | Takeaway |
|---|---|---|
| braedonsaunders/homerun | 233 | full platform scope: strategies+backtest+copy+dashboard |
| echandsome/Polymarket-betting-bot | 107 | copy-bot + strategy-bot split for prediction markets |
| ogunjobiFX/MT4-MT5-Forex-Signal-Copier-Telegram-Bot | 265 | Telegram-signal → MT4/5 sizing pipeline |
| abhidp/tradingview-to-metatrader5 | 103 | TradingView webhook → MT5 bridge (our own bridge parity) |
| TheSnowGuru/PyTrader | 1.1k | drag-n-drop EA + websocket API for MT4/5 |
| darwinex/dwx-zeromq-connector | 372 | ZeroMQ MT bridge protocol design |
| darwinex/dwxconnect | 238 | any-language MT bridge (file-based protocol) |
| slowfound/metatrader5-quant-server-python | 224 | MT5+VNC+Flask in Docker (our single-server mode) |
| Joaopeuko/Mql5-Python-Integration | 217 | MQL5↔Python socket protocol |
| Quantreo/MetaTrader-5-AUTOMATED-TRADING-using-Python | 214 | MT5 strategy notebooks |
| jimtin/algorithmic_trading_bot | 167 | MT5+Binance multi-venue bot structure |
| Ichinga-Samuel/aiomql | 154 | async MT5 python wrapper (mirrors our async design) |
| devcartel/pymt5 | 148 | MT5 gateway API shape |
| MT5-Automation-Labs/mt5-xauusd-bot | 137 | multi-strategy + shared risk layer |
| GifariKemal/xaubot-ai | 125 | XGBoost + SMC + HMM regime detection |
| Roffild/RoffildLibrary | 120 | MQL5+Python+Spark data path |

### C. Bots / execution / market making
| Repo | Stars | Takeaway |
|---|---|---|
| freqtrade/freqtrade | 57k | dry-run, hyperopt, FreqAI (integrated) |
| ccxt/ccxt | 45k | unified exchange API (integrated) |
| hummingbot/hummingbot | 21k | market-making controllers/executors (integrated) |
| nkaz001/hftbacktest | 5.2k | L2/L3 queue-position + latency backtests |
| Drakkar-Software/OctoBot | 7.0k | AI/grid/DCA + TradingView alerts + web UI |
| Superalgos/Superalgos | 5.8k | visual strategy designer (our no-code builder parity) |
| chrisleekr/binance-trading-bot | 5.6k | pluggable strategies + live dashboard + MCP agent |
| ccxt/binance-trade-bot | 8.8k | accumulation-bot pattern |
| CryptoSignal/Crypto-Signal | 5.7k | TA signal bot structure |
| freqtrade/freqtrade-strategies | 5.7k | strategy collection to port |
| askmike/gekko | 10k | historic UI/UX lessons |
| DeviaVir/zenbot | 8.2k | simulator+live parity concept |
| miaolz123/samaritan | 590 | Go engine structure |
| s-brez/trading-server | 678 | multi-venue OMS + %-per-strategy capital allocation |

### D. Data / tooling / journals / terminals
| Repo | Stars | Takeaway |
|---|---|---|
| OpenBB-finance/OpenBB | ~40k | platform scope (integrated) |
| ranaroussi/yfinance | ~16k | data source (integrated) |
| man-group/ArcticDB | ~4k | tick storage (integrated) |
| goldmansachs/gs-quant | ~8k | derivatives analytics (integrated) |
| shiyu-coder/Kronos | ~3k | K-line foundation model (integrated) |
| alpacahq/alpaca-mcp-server | ~2k | broker MCP (integrated) |
| janestreet/agent_skills | ~2k | SKILL.md instruction pattern (integrated) |
| TimoDiehm/imc-prosperity-3 | ~2k | book visualizer, Wall-Mid, regression (integrated) |
| Eleven-Trading/TradeNote | 987 | journal UX: sessions, tags, recollection |
| LuxAlgo/trade-journal | 641 | broker sync + P&L calendar + AI reflection |
| tradoor-terminal/tradoor | 433 | DOM/footprint/TPO terminal in WebGL/WASM |
| jackson-cmd/zeus-options-terminal | 380 | options terminal + Greeks + MCP server |
| GeneBO98/tradetally | 360 | TraderVue-style analytics |
| Cursivez/journalit | 270 | broker importers + prop-firm rule workflows |
| vincentkoc/dexscraper | 122 | DEX screener SDK for token discovery |
| huseinzol05/Stock-Prediction-Models | 9.5k | model zoo reference |
| chibui191/bitcoin_volatility_forecasting | 313 | GARCH + LSTM vol forecasting |
| Albert-Z-Guo/Deep-Reinforcement-Stock-Trading | 688 | modular RL portfolio management |
| stock-top-papers (marcuswang6) | 502 | research paper tracking |
| Barca0412/Introduction-to-Quantitative-Finance | 1.9k | curriculum/refs |

### E. Charting / UI libraries
| Repo | Stars | Takeaway |
|---|---|---|
| klinecharts/KLineChart (+ /pro) | ~10k / 354 | lightweight kline charting for market views |
| TradingView/lightweight-charts | ~10k | candles/depth rendering |
| apache/echarts | 67k | general dashboards |
| recharts/recharts | 27k | React charting (already used) |
| airbnb/visx | 21k | low-level viz primitives |
| d3/d3 | 114k | scales/transitions |
| shadcn-ui/ui | ~80k | component system (already our base) |
| chartjs/Chart.js | 67k | simple canvases |

### F. Well-known libraries informing our engines
TA-Lib / pandas-ta / stockstats (indicators), PyPortfolioOpt + Riskfolio-Lib +
QuantLib + empyrical (portfolio/risk/analytics math), python-binance + ib_async
+ oandapyV20 (broker SDK patterns), vn.py (~25k, event-gateway architecture),
StockSharp (~7.9k, C# multi-venue), QUANTAXIS (~13k, CN market data pipeline),
MetaApi cloud (metered MT5 access model), TARDIS-dev (tick data replay).

## 3. Priority improvements adopted for v3.2

1. **Copier pro features** (from TradersConnect model, our own implementation):
   monitor-existing status, timed pause + auto-resume, per-symbol overrides,
   magic/comment filters, delay window, copier templates.
2. **Account sharing** (grant/revoke scoped account access, no credential
   sharing) — they list it as "coming soon"; we ship it first.
3. **Performance certificates** — public shareable read-only analytics token.
4. **Feature-request board with voting** (their /feature-requests page).
5. **Research grounding** — this document tracks every external concept and
   where it landed in the codebase.

## 4. Not adopted (and why)

- Native HFT queue-position backtests (hftbacktest) — needs Rust L2 data
  pipelines; our event-driven backtester covers the current scope. Revisit when
  tick data lands in ArcticDB storage.
- EA fleet hosting with dedicated environments — infrastructure-heavy; our
  single-server Docker mode is the deployment story today.
- Options Greeks terminals (zeus) — options desk is out of current scope;
  gs-quant integration covers analytics when needed.
- Prediction-market copy bots — ccxt already covers Polymarket/Kalshi venues at
  the adapter layer.
