"use client";

import { ReactNode } from "react";

const styles = {
  container: { display: "flex", minHeight: "100vh" },
  sidebar: {
    width: 260,
    position: "fixed" as const,
    left: 0,
    top: 0,
    bottom: 0,
    background: "var(--bg-card)",
    borderRight: "1px solid var(--border)",
    padding: "24px 16px",
    overflowY: "auto" as const,
    zIndex: 10,
  },
  sidebarTitle: {
    fontSize: 16,
    fontWeight: 700,
    color: "var(--accent)",
    marginBottom: 20,
    letterSpacing: "-0.01em",
  },
  navList: { listStyle: "none", padding: 0, margin: 0 },
  navItem: { marginBottom: 2 },
  navLink: {
    display: "block",
    padding: "5px 10px",
    borderRadius: 6,
    fontSize: 13,
    color: "var(--text-muted)",
    cursor: "pointer",
    transition: "all 0.15s",
    textDecoration: "none",
  },
  main: {
    marginLeft: 260,
    padding: "32px 48px",
    maxWidth: 900,
    width: "100%",
  } as const,
  badge: (color: string): React.CSSProperties => ({
    display: "inline-block",
    padding: "2px 8px",
    borderRadius: 4,
    fontSize: 11,
    fontWeight: 700,
    color: "#fff",
    background: color,
    textTransform: "uppercase" as const,
    letterSpacing: "0.05em",
    marginRight: 8,
    verticalAlign: "middle",
  }),
  endpointPath: {
    fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
    fontSize: 14,
    fontWeight: 600,
    display: "inline-block",
    verticalAlign: "middle",
  },
  section: {
    marginBottom: 48,
  } as const,
  card: {
    background: "var(--bg-card)",
    border: "1px solid var(--border)",
    borderRadius: 8,
    padding: 20,
    marginBottom: 16,
  },
  paramTable: {
    width: "100%",
    borderCollapse: "collapse" as const,
    marginBottom: 16,
    fontSize: 13,
  },
  codeBlock: {
    background: "var(--bg)",
    border: "1px solid var(--border)",
    borderRadius: 8,
    padding: 16,
    fontSize: 12,
    lineHeight: 1.5,
    overflowX: "auto" as const,
    marginBottom: 16,
  },
};

const navItems = [
  "Getting Started",
  "Authentication",
  "Base URL",
  "Health",
  "Market Data",
  "Trading",
  "Strategies & Bots",
  "Alerts & Journal",
  "AI Agents",
  "System",
  "Admin",
  "WebSocket",
  "Broker Test",
  "Error Codes",
  "Rate Limiting",
];

function Badge({ color, label }: { color: string; label: string }) {
  return <span style={styles.badge(color)}>{label}</span>;
}

function EndpointHeader({
  method,
  path,
  color,
}: {
  method: string;
  path: string;
  color: string;
}) {
  return (
    <div style={{ marginBottom: 12 }}>
      <Badge color={color} label={method} />
      <span style={styles.endpointPath}>{path}</span>
    </div>
  );
}

function ParamTable({
  params,
}: {
  params: { name: string; type: string; required: string; description: string }[];
}) {
  if (!params.length) return null;
  return (
    <table style={styles.paramTable}>
      <thead>
        <tr>
          <th>Name</th>
          <th>Type</th>
          <th>Required</th>
          <th>Description</th>
        </tr>
      </thead>
      <tbody>
        {params.map((p) => (
          <tr key={p.name}>
            <td>
              <code>{p.name}</code>
            </td>
            <td>{p.type}</td>
            <td>{p.required}</td>
            <td>{p.description}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Code({ children }: { children: ReactNode }) {
  return <pre style={styles.codeBlock}>{children}</pre>;
}

function EndpointCard({
  method,
  path,
  color,
  description,
  params = [],
  curl,
  response,
}: {
  method: string;
  path: string;
  color: string;
  description: string;
  params?: { name: string; type: string; required: string; description: string }[];
  curl: string;
  response: string;
}) {
  return (
    <div style={styles.card} id={path.replace(/[\/{}|]/g, "-")}>
      <EndpointHeader method={method} path={path} color={color} />
      <p style={{ color: "var(--text-muted)", marginBottom: 16, fontSize: 14 }}>
        {description}
      </p>
      <ParamTable params={params} />
      <p style={{ fontSize: 12, fontWeight: 600, color: "var(--text-muted)", marginBottom: 6 }}>
        Example Request
      </p>
      <Code>{curl}</Code>
      <p style={{ fontSize: 12, fontWeight: 600, color: "var(--text-muted)", marginBottom: 6 }}>
        Example Response
      </p>
      <Code>{response}</Code>
    </div>
  );
}

function Section({ title, id, children }: { title: string; id: string; children: ReactNode }) {
  return (
    <div style={styles.section} id={id}>
      <h2 style={{ marginTop: 0 }}>{title}</h2>
      {children}
    </div>
  );
}

export default function DocsPage() {
  const scrollTo = (id: string) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div style={styles.container}>
      <nav style={styles.sidebar}>
        <div style={styles.sidebarTitle}>MJ Trader API</div>
        <ul style={styles.navList}>
          {navItems.map((item) => {
            const id = item.toLowerCase().replace(/[\s&]+/g, "-");
            return (
              <li key={item} style={styles.navItem}>
                <a
                  style={styles.navLink}
                  onClick={(e) => {
                    e.preventDefault();
                    scrollTo(id);
                  }}
                  href={`#${id}`}
                >
                  {item}
                </a>
              </li>
            );
          })}
        </ul>
      </nav>

      <main style={styles.main}>
        <h1 style={{ marginTop: 0 }}>MJ Trader API Documentation</h1>
        <p style={{ color: "var(--text-muted)", marginBottom: 32, fontSize: 15 }}>
          Complete API reference for the MJ Trading Platform. All endpoints return JSON responses.
        </p>

        <Section title="Getting Started" id="getting-started">
          <p>
            The MJ Trader API provides programmatic access to trading functionality, market data,
            strategy management, and system administration. All API requests require authentication
            via API key passed in the <code>X-API-Key</code> header.
          </p>
        </Section>

        <Section title="Authentication" id="authentication">
          <p>
            Include your API key in every request using the <code>X-API-Key</code> header:
          </p>
          <Code>{`curl -H "X-API-Key: your-api-key" http://localhost:8000/api/v1/health`}</Code>
          <p>
            API keys are managed via the admin dashboard. Unauthenticated requests receive a{" "}
            <code>401 Unauthorized</code> response.
          </p>
        </Section>

        <Section title="Base URL" id="base-url">
          <p>All API endpoints are prefixed with:</p>
          <Code>http://localhost:8000/api/v1</Code>
          <p>
            For real-time data, use the WebSocket endpoint at <code>ws://localhost:8000/ws</code>.
          </p>
        </Section>

        <Section title="Health" id="health">
          <EndpointCard
            method="GET"
            path="/api/v1/health"
            color="var(--green)"
            description="System health check. Returns the current status of the API server and its dependencies."
            curl={`curl -H "X-API-Key: your-api-key" http://localhost:8000/api/v1/health`}
            response={JSON.stringify({ status: "ok", timestamp: "2026-05-30T12:00:00Z", uptime: 86400 }, null, 2)}
          />
        </Section>

        <Section title="Market Data" id="market-data">
          <EndpointCard
            method="GET"
            path="/api/v1/candles?symbol=BTCUSD&timeframe=1h&limit=100"
            color="var(--green)"
            description="Fetch candle (OHLCV) data for a given symbol and timeframe."
            params={[
              { name: "symbol", type: "string", required: "Yes", description: "Trading pair symbol (e.g. BTCUSD)" },
              { name: "timeframe", type: "string", required: "Yes", description: "Candle interval: 1m, 5m, 15m, 30m, 1h, 4h, 1d" },
              { name: "limit", type: "integer", required: "No", description: "Number of candles to return (default: 100, max: 1000)" },
              { name: "from", type: "string (ISO8601)", required: "No", description: "Start timestamp" },
              { name: "to", type: "string (ISO8601)", required: "No", description: "End timestamp" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/candles?symbol=BTCUSD&timeframe=1h&limit=3"`}
            response={JSON.stringify({
              symbol: "BTCUSD",
              timeframe: "1h",
              candles: [
                { time: "2026-05-30T10:00:00Z", open: 68420.5, high: 68750.0, low: 68300.0, close: 68680.0, volume: 1250.3 },
                { time: "2026-05-30T11:00:00Z", open: 68680.0, high: 68900.0, low: 68510.0, close: 68750.0, volume: 980.7 },
                { time: "2026-05-30T12:00:00Z", open: 68750.0, high: 69200.0, low: 68600.0, close: 69100.0, volume: 1502.1 },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/symbols?broker=mt5"
            color="var(--green)"
            description="List all available trading symbols for the specified broker."
            params={[
              { name: "broker", type: "string", required: "No", description: "Broker name filter (e.g. mt5, binance)" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/symbols?broker=mt5"`}
            response={JSON.stringify({
              symbols: [
                { name: "BTCUSD", description: "Bitcoin vs US Dollar", broker: "mt5" },
                { name: "ETHUSD", description: "Ethereum vs US Dollar", broker: "mt5" },
                { name: "XAUUSD", description: "Gold vs US Dollar", broker: "mt5" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/symbols/canonical"
            color="var(--green)"
            description="List canonical (standardized) symbols across all brokers."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/symbols/canonical"`}
            response={JSON.stringify({
              canonical_symbols: ["BTCUSD", "ETHUSD", "XAUUSD", "SPX500", "US30", "NAS100"],
            }, null, 2)}
          />
        </Section>

        <Section title="Trading" id="trading">
          <EndpointCard
            method="GET"
            path="/api/v1/trades?status=open&symbol=BTCUSD&limit=50"
            color="var(--green)"
            description="List trades with optional filters for status and symbol."
            params={[
              { name: "status", type: "string", required: "No", description: "Filter by status: open, closed, pending" },
              { name: "symbol", type: "string", required: "No", description: "Filter by trading symbol" },
              { name: "limit", type: "integer", required: "No", description: "Maximum number of trades to return" },
              { name: "offset", type: "integer", required: "No", description: "Number of trades to skip" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/trades?status=open&limit=2"`}
            response={JSON.stringify({
              trades: [
                { id: "t-001", symbol: "BTCUSD", type: "buy", volume: 0.1, openPrice: 68500.0, currentPrice: 69100.0, profit: 60.0, status: "open", openTime: "2026-05-30T08:00:00Z" },
                { id: "t-002", symbol: "ETHUSD", type: "sell", volume: 1.5, openPrice: 3500.0, currentPrice: 3470.0, profit: 45.0, status: "open", openTime: "2026-05-30T09:00:00Z" },
              ],
              total: 2,
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/trades"
            color="var(--orange)"
            description="Create a new trade (market or limit order)."
            params={[
              { name: "symbol", type: "string", required: "Yes", description: "Trading symbol" },
              { name: "type", type: "string", required: "Yes", description: "Order type: buy or sell" },
              { name: "volume", type: "number", required: "Yes", description: "Trade volume/quantity" },
              { name: "orderType", type: "string", required: "No", description: "market or limit (default: market)" },
              { name: "price", type: "number", required: "No", description: "Limit price (required if orderType=limit)" },
              { name: "stopLoss", type: "number", required: "No", description: "Stop loss price" },
              { name: "takeProfit", type: "number", required: "No", description: "Take profit price" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"symbol":"BTCUSD","type":"buy","volume":0.1,"stopLoss":68000,"takeProfit":70000}' http://localhost:8000/api/v1/trades`}
            response={JSON.stringify({
              id: "t-003",
              symbol: "BTCUSD",
              type: "buy",
              volume: 0.1,
              openPrice: 69100.0,
              status: "open",
              stopLoss: 68000,
              takeProfit: 70000,
              openTime: "2026-05-30T12:00:00Z",
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/positions"
            color="var(--green)"
            description="Get all currently open positions with unrealized P&L."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/positions"`}
            response={JSON.stringify({
              positions: [
                { symbol: "BTCUSD", type: "buy", volume: 0.1, openPrice: 68500.0, currentPrice: 69100.0, unrealizedPL: 60.0, openTime: "2026-05-30T08:00:00Z" },
                { symbol: "ETHUSD", type: "sell", volume: 1.5, openPrice: 3500.0, currentPrice: 3470.0, unrealizedPL: 45.0, openTime: "2026-05-30T09:00:00Z" },
              ],
              totalUnrealizedPL: 105.0,
            }, null, 2)}
          />
        </Section>

        <Section title="Strategies &amp; Bots" id="strategies-&-bots">
          <EndpointCard
            method="GET"
            path="/api/v1/strategies"
            color="var(--green)"
            description="List all trading strategies."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/strategies"`}
            response={JSON.stringify({
              strategies: [
                { id: "strat-001", name: "MACD Crossover", type: "technical", status: "active", createdAt: "2026-05-01T00:00:00Z" },
                { id: "strat-002", name: "Grid Trading", type: "market_making", status: "inactive", createdAt: "2026-05-15T00:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/strategies"
            color="var(--orange)"
            description="Create a new trading strategy."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Strategy name" },
              { name: "type", type: "string", required: "Yes", description: "Strategy type: technical, market_making, arbitrage" },
              { name: "config", type: "object", required: "Yes", description: "Strategy configuration parameters" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"name":"RSI Mean Reversion","type":"technical","config":{"period":14,"oversold":30,"overbought":70,"symbol":"BTCUSD"}}' http://localhost:8000/api/v1/strategies`}
            response={JSON.stringify({ id: "strat-003", name: "RSI Mean Reversion", type: "technical", status: "inactive", config: { period: 14, oversold: 30, overbought: 70, symbol: "BTCUSD" }, createdAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/strategies/{id}/deploy"
            color="var(--orange)"
            description="Deploy a strategy for live execution."
            params={[
              { name: "id", type: "string", required: "Yes", description: "Strategy ID (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/strategies/strat-003/deploy"`}
            response={JSON.stringify({ id: "strat-003", name: "RSI Mean Reversion", status: "deployed", deployedAt: "2026-05-30T12:05:00Z" }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/bots"
            color="var(--green)"
            description="List all trading bots."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/bots"`}
            response={JSON.stringify({
              bots: [
                { id: "bot-001", name: "BTC Scalper", strategy: "strat-001", status: "running", symbol: "BTCUSD", createdAt: "2026-05-10T00:00:00Z" },
                { id: "bot-002", name: "ETH Grid", strategy: "strat-002", status: "stopped", symbol: "ETHUSD", createdAt: "2026-05-20T00:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/bots"
            color="var(--orange)"
            description="Create a new trading bot."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Bot name" },
              { name: "strategyId", type: "string", required: "Yes", description: "Strategy ID to associate" },
              { name: "symbol", type: "string", required: "Yes", description: "Trading symbol" },
              { name: "config", type: "object", required: "No", description: "Bot-specific configuration overrides" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"name":"ETH Scalper","strategyId":"strat-001","symbol":"ETHUSD"}' http://localhost:8000/api/v1/bots`}
            response={JSON.stringify({ id: "bot-003", name: "ETH Scalper", strategyId: "strat-001", symbol: "ETHUSD", status: "created", createdAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/bots/{id}/start"
            color="var(--orange)"
            description="Start a trading bot."
            params={[
              { name: "id", type: "string", required: "Yes", description: "Bot ID (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/bots/bot-003/start"`}
            response={JSON.stringify({ id: "bot-003", name: "ETH Scalper", status: "running", startedAt: "2026-05-30T12:01:00Z" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/bots/{id}/stop"
            color="var(--orange)"
            description="Stop a running trading bot."
            params={[
              { name: "id", type: "string", required: "Yes", description: "Bot ID (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/bots/bot-001/stop"`}
            response={JSON.stringify({ id: "bot-001", name: "BTC Scalper", status: "stopped", stoppedAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />
        </Section>

        <Section title="Alerts &amp; Journal" id="alerts-&-journal">
          <EndpointCard
            method="GET"
            path="/api/v1/alerts"
            color="var(--green)"
            description="List all alerts."
            params={[
              { name: "status", type: "string", required: "No", description: "Filter by status: active, triggered, dismissed" },
              { name: "symbol", type: "string", required: "No", description: "Filter by symbol" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/alerts"`}
            response={JSON.stringify({
              alerts: [
                { id: "alert-001", symbol: "BTCUSD", condition: "price > 70000", status: "active", createdAt: "2026-05-29T00:00:00Z" },
                { id: "alert-002", symbol: "ETHUSD", condition: "price < 3400", status: "triggered", triggeredAt: "2026-05-30T10:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/alerts"
            color="var(--orange)"
            description="Create a new price alert."
            params={[
              { name: "symbol", type: "string", required: "Yes", description: "Trading symbol" },
              { name: "condition", type: "string", required: "Yes", description: "Alert condition (e.g. price > 70000)" },
              { name: "message", type: "string", required: "No", description: "Custom notification message" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"symbol":"BTCUSD","condition":"price > 70000","message":"BTC broke 70k!"}' http://localhost:8000/api/v1/alerts`}
            response={JSON.stringify({ id: "alert-003", symbol: "BTCUSD", condition: "price > 70000", message: "BTC broke 70k!", status: "active", createdAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/journal?symbol=BTCUSD&limit=50"
            color="var(--green)"
            description="List trading journal entries with optional filters."
            params={[
              { name: "symbol", type: "string", required: "No", description: "Filter by trading symbol" },
              { name: "limit", type: "integer", required: "No", description: "Maximum entries to return" },
              { name: "from", type: "string (ISO8601)", required: "No", description: "Start date filter" },
              { name: "to", type: "string (ISO8601)", required: "No", description: "End date filter" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/journal?limit=2"`}
            response={JSON.stringify({
              entries: [
                { id: "j-001", symbol: "BTCUSD", type: "trade", note: "Entered long on support breakout", rating: 4, createdAt: "2026-05-30T08:00:00Z" },
                { id: "j-002", symbol: "ETHUSD", type: "analysis", note: "ETH showing bearish divergence on RSI", rating: 3, createdAt: "2026-05-30T09:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/journal"
            color="var(--orange)"
            description="Create a new journal entry."
            params={[
              { name: "symbol", type: "string", required: "No", description: "Related trading symbol" },
              { name: "type", type: "string", required: "Yes", description: "Entry type: trade, analysis, reflection, plan" },
              { name: "note", type: "string", required: "Yes", description: "Journal entry content" },
              { name: "rating", type: "integer", required: "No", description: "Rating 1-5" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"symbol":"BTCUSD","type":"reflection","note":"Good trade, followed the plan exactly. Need to work on taking profits earlier.","rating":4}' http://localhost:8000/api/v1/journal`}
            response={JSON.stringify({ id: "j-003", symbol: "BTCUSD", type: "reflection", note: "Good trade, followed the plan exactly. Need to work on taking profits earlier.", rating: 4, createdAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />
        </Section>

        <Section title="AI Agents" id="ai-agents">
          <EndpointCard
            method="GET"
            path="/api/v1/agents"
            color="var(--green)"
            description="List all AI agents."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/agents"`}
            response={JSON.stringify({
              agents: [
                { id: "agent-001", name: "Market Analyzer", type: "analysis", status: "running", model: "gpt-4", createdAt: "2026-05-01T00:00:00Z" },
                { id: "agent-002", name: "Sentiment Scanner", type: "sentiment", status: "idle", model: "gpt-4", createdAt: "2026-05-15T00:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/agents/{id}/start"
            color="var(--orange)"
            description="Start an AI agent."
            params={[
              { name: "id", type: "string", required: "Yes", description: "Agent ID (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/agents/agent-002/start"`}
            response={JSON.stringify({ id: "agent-002", name: "Sentiment Scanner", status: "running", startedAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/agents/{id}/stop"
            color="var(--orange)"
            description="Stop an AI agent."
            params={[
              { name: "id", type: "string", required: "Yes", description: "Agent ID (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/agents/agent-001/stop"`}
            response={JSON.stringify({ id: "agent-001", name: "Market Analyzer", status: "stopped", stoppedAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/agents/query"
            color="var(--orange)"
            description="Query an AI agent for analysis or insights."
            params={[
              { name: "agentId", type: "string", required: "Yes", description: "Agent ID to query" },
              { name: "query", type: "string", required: "Yes", description: "Query or prompt for the agent" },
              { name: "context", type: "object", required: "No", description: "Additional context data" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"agentId":"agent-001","query":"Analyze BTCUSD current market conditions","context":{"symbol":"BTCUSD","timeframe":"1h"}}' http://localhost:8000/api/v1/agents/query`}
            response={JSON.stringify({
              agentId: "agent-001",
              query: "Analyze BTCUSD current market conditions",
              response: "BTCUSD is showing bullish momentum on the 1h chart. Price is above both the 50 and 200 EMA. RSI is at 62, suggesting room for further upside. Key resistance at 69500, support at 68200.",
              timestamp: "2026-05-30T12:00:00Z",
            }, null, 2)}
          />
        </Section>

        <Section title="System" id="system">
          <EndpointCard
            method="GET"
            path="/api/v1/system/stats"
            color="var(--green)"
            description="Get system-wide statistics including trade counts, active bots, and performance metrics."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/system/stats"`}
            response={JSON.stringify({
              totalTrades: 1523,
              openTrades: 12,
              activeBots: 3,
              activeAgents: 1,
              totalProfit: 4520.75,
              winRate: 62.5,
              uptime: 86400,
              memoryUsage: "256MB",
              cpuUsage: 12.5,
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/system/logs?level=INFO&limit=50"
            color="var(--green)"
            description="Retrieve system logs with level and limit filters."
            params={[
              { name: "level", type: "string", required: "No", description: "Log level filter: DEBUG, INFO, WARN, ERROR" },
              { name: "limit", type: "integer", required: "No", description: "Maximum log entries to return" },
              { name: "from", type: "string (ISO8601)", required: "No", description: "Start timestamp" },
              { name: "to", type: "string (ISO8601)", required: "No", description: "End timestamp" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/system/logs?level=ERROR&limit=2"`}
            response={JSON.stringify({
              logs: [
                { time: "2026-05-30T11:55:00Z", level: "ERROR", message: "Connection timeout for broker mt5", module: "broker.mt5" },
                { time: "2026-05-30T11:50:00Z", level: "ERROR", message: "Rate limit exceeded for Binance API", module: "broker.binance" },
              ],
            }, null, 2)}
          />
        </Section>

        <Section title="Admin" id="admin">
          <EndpointCard
            method="GET"
            path="/api/v1/admin/dashboard"
            color="var(--green)"
            description="Get admin dashboard summary data."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/dashboard"`}
            response={JSON.stringify({
              activeConnections: 2,
              totalTerminals: 3,
              activeBots: 3,
              pendingTrades: 5,
              systemLoad: 0.25,
              lastRecovery: "2026-05-29T00:00:00Z",
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/terminals"
            color="var(--green)"
            description="List all registered trading terminals."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/terminals"`}
            response={JSON.stringify({
              terminals: [
                { name: "mt5-main", type: "mt5", status: "connected", lastSeen: "2026-05-30T12:00:00Z" },
                { name: "mt5-backup", type: "mt5", status: "disconnected", lastSeen: "2026-05-29T00:00:00Z" },
                { name: "binance-spot", type: "binance", status: "connected", lastSeen: "2026-05-30T12:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/terminals"
            color="var(--orange)"
            description="Register a new trading terminal."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Terminal name" },
              { name: "type", type: "string", required: "Yes", description: "Terminal type (mt5, binance, etc.)" },
              { name: "config", type: "object", required: "Yes", description: "Connection configuration" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"name":"mt5-new","type":"mt5","config":{"host":"localhost","port":443,"account":"12345"}}' http://localhost:8000/api/v1/admin/terminals`}
            response={JSON.stringify({ name: "mt5-new", type: "mt5", status: "registered", config: { host: "localhost", port: 443, account: "12345" }, createdAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="DELETE"
            path="/api/v1/admin/terminals/{name}"
            color="var(--red)"
            description="Remove a registered terminal."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Terminal name (path parameter)" },
            ]}
            curl={`curl -X DELETE -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/terminals/mt5-backup"`}
            response={JSON.stringify({ message: "Terminal mt5-backup removed", name: "mt5-backup" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/terminals/{name}/connect|disconnect|test"
            color="var(--orange)"
            description="Perform an action on a terminal: connect, disconnect, or test connection."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Terminal name (path parameter)" },
              { name: "action", type: "string", required: "Yes", description: "Action: connect, disconnect, or test (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/terminals/mt5-main/test"`}
            response={JSON.stringify({ terminal: "mt5-main", action: "test", result: "Connection successful (latency: 45ms)" }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/ingestion"
            color="var(--green)"
            description="Get data ingestion status."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/ingestion"`}
            response={JSON.stringify({
              status: "running",
              lastSync: "2026-05-30T12:00:00Z",
              queues: { marketData: 150, trades: 12, signals: 0 },
              errors: [],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/ingestion/start|stop|restart"
            color="var(--orange)"
            description="Control the data ingestion pipeline."
            params={[
              { name: "action", type: "string", required: "Yes", description: "Action: start, stop, or restart (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/ingestion/restart"`}
            response={JSON.stringify({ status: "restarting", message: "Ingestion pipeline is restarting" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/recovery"
            color="var(--orange)"
            description="Trigger a system recovery operation."
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/recovery"`}
            response={JSON.stringify({ status: "recovery_started", message: "System recovery initiated. This may take several minutes.", startedAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/trades?limit=25"
            color="var(--green)"
            description="Admin view of all trades with full details."
            params={[
              { name: "limit", type: "integer", required: "No", description: "Maximum trades to return" },
              { name: "status", type: "string", required: "No", description: "Filter by status" },
              { name: "symbol", type: "string", required: "No", description: "Filter by symbol" },
            ]}
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/trades?limit=2"`}
            response={JSON.stringify({
              trades: [
                { id: "t-001", symbol: "BTCUSD", type: "buy", volume: 0.1, openPrice: 68500.0, closePrice: null, profit: null, status: "open", terminal: "mt5-main", openTime: "2026-05-30T08:00:00Z" },
                { id: "t-002", symbol: "ETHUSD", type: "sell", volume: 1.5, openPrice: 3500.0, closePrice: 3470.0, profit: 45.0, status: "closed", terminal: "mt5-main", openTime: "2026-05-30T06:00:00Z", closeTime: "2026-05-30T10:00:00Z" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/bots"
            color="var(--green)"
            description="Admin view of all bots with extended details."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/bots"`}
            response={JSON.stringify({
              bots: [
                { id: "bot-001", name: "BTC Scalper", strategy: "MACD Crossover", status: "running", symbol: "BTCUSD", trades: 45, profit: 320.5, terminal: "mt5-main" },
                { id: "bot-002", name: "ETH Grid", strategy: "Grid Trading", status: "stopped", symbol: "ETHUSD", trades: 12, profit: -50.0, terminal: "binance-spot" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/strategies"
            color="var(--green)"
            description="Admin view of all strategies with extended metadata."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/strategies"`}
            response={JSON.stringify({
              strategies: [
                { id: "strat-001", name: "MACD Crossover", type: "technical", status: "active", botCount: 2, totalTrades: 450, totalProfit: 3200.0 },
                { id: "strat-002", name: "Grid Trading", type: "market_making", status: "inactive", botCount: 1, totalTrades: 120, totalProfit: -150.0 },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/config"
            color="var(--green)"
            description="Retrieve the current system configuration."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/config"`}
            response={JSON.stringify({
              maxTradeSize: 10.0,
              defaultStopLoss: 0.02,
              defaultTakeProfit: 0.04,
              rateLimitPerMinute: 60,
              logLevel: "INFO",
              maintenanceMode: false,
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/config"
            color="var(--orange)"
            description="Update system configuration. Only provided fields will be updated."
            params={[
              { name: "maxTradeSize", type: "number", required: "No", description: "Maximum allowed trade size" },
              { name: "defaultStopLoss", type: "number", required: "No", description: "Default stop loss percentage" },
              { name: "defaultTakeProfit", type: "number", required: "No", description: "Default take profit percentage" },
              { name: "rateLimitPerMinute", type: "integer", required: "No", description: "API rate limit per minute" },
              { name: "logLevel", type: "string", required: "No", description: "Logging level" },
              { name: "maintenanceMode", type: "boolean", required: "No", description: "Enable/disable maintenance mode" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"maxTradeSize":5.0,"maintenanceMode":false}' http://localhost:8000/api/v1/admin/config`}
            response={JSON.stringify({
              message: "Configuration updated",
              changes: { maxTradeSize: { old: 10.0, new: 5.0 }, maintenanceMode: { old: true, new: false } },
            }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/symbol-map"
            color="var(--green)"
            description="Retrieve the symbol mapping configuration (maps broker symbols to canonical symbols)."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/symbol-map"`}
            response={JSON.stringify({
              mappings: [
                { canonical: "BTCUSD", mt5: "BTCUSD.m", binance: "BTCUSDT" },
                { canonical: "ETHUSD", mt5: "ETHUSD.m", binance: "ETHUSDT" },
                { canonical: "XAUUSD", mt5: "XAUUSD.m", binance: null },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/symbol-map"
            color="var(--orange)"
            description="Update the symbol mapping configuration."
            params={[
              { name: "canonical", type: "string", required: "Yes", description: "Canonical symbol name" },
              { name: "mt5", type: "string", required: "No", description: "MT5 broker symbol name" },
              { name: "binance", type: "string", required: "No", description: "Binance symbol name" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"canonical":"SOLUSD","mt5":"SOLUSD.m","binance":"SOLUSDT"}' http://localhost:8000/api/v1/admin/symbol-map`}
            response={JSON.stringify({ message: "Symbol mapping updated", canonical: "SOLUSD", mt5: "SOLUSD.m", binance: "SOLUSDT" }, null, 2)}
          />

          <EndpointCard
            method="GET"
            path="/api/v1/admin/brokers"
            color="var(--green)"
            description="List all configured broker connections."
            curl={`curl -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/brokers"`}
            response={JSON.stringify({
              brokers: [
                { name: "mt5-main", type: "mt5", status: "connected", account: "12345", server: "ICMarkets-Demo" },
                { name: "binance-spot", type: "binance", status: "connected", account: "test@email.com", server: "binance.com" },
              ],
            }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/brokers"
            color="var(--orange)"
            description="Add a new broker connection."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Broker connection name" },
              { name: "type", type: "string", required: "Yes", description: "Broker type (mt5, binance, etc.)" },
              { name: "credentials", type: "object", required: "Yes", description: "Connection credentials" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"name":"ftx-us","type":"ftx","credentials":{"apiKey":"...","apiSecret":"..."}}' http://localhost:8000/api/v1/admin/brokers`}
            response={JSON.stringify({ name: "ftx-us", type: "ftx", status: "registered", createdAt: "2026-05-30T12:00:00Z" }, null, 2)}
          />

          <EndpointCard
            method="DELETE"
            path="/api/v1/admin/brokers/{name}"
            color="var(--red)"
            description="Remove a broker connection."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Broker name (path parameter)" },
            ]}
            curl={`curl -X DELETE -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/brokers/ftx-us"`}
            response={JSON.stringify({ message: "Broker ftx-us removed", name: "ftx-us" }, null, 2)}
          />

          <EndpointCard
            method="POST"
            path="/api/v1/admin/brokers/{name}/connect|disconnect"
            color="var(--orange)"
            description="Connect or disconnect a broker."
            params={[
              { name: "name", type: "string", required: "Yes", description: "Broker name (path parameter)" },
              { name: "action", type: "string", required: "Yes", description: "Action: connect or disconnect (path parameter)" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" "http://localhost:8000/api/v1/admin/brokers/mt5-main/connect"`}
            response={JSON.stringify({ name: "mt5-main", action: "connect", status: "connected", message: "Successfully connected to mt5-main" }, null, 2)}
          />
        </Section>

        <Section title="WebSocket" id="websocket">
          <EndpointCard
            method="WebSocket"
            path="ws://localhost:8000/ws"
            color="var(--purple)"
            description="Connect to the real-time data stream for live market data, trade updates, and system events."
            params={[
              { name: "token", type: "string", required: "Yes", description: "Authentication token (query parameter)" },
            ]}
            curl={`# Connect via WebSocket
wscat -c "ws://localhost:8000/ws?token=your-api-key"

# Subscribe to market data channels
{"type":"subscribe","channel":"candles","symbol":"BTCUSD","timeframe":"1m"}
{"type":"subscribe","channel":"trades","symbol":"BTCUSD"}
{"type":"subscribe","channel":"positions"}`}
            response={JSON.stringify({
              type: "candle",
              data: { symbol: "BTCUSD", time: "2026-05-30T12:01:00Z", open: 69100.0, high: 69250.0, low: 69050.0, close: 69200.0, volume: 85.3 },
            }, null, 2)}
          />
          <p style={{ marginTop: 8, fontSize: 14, color: "var(--text-muted)" }}>
            After connecting, authenticate and subscribe to channels by sending JSON messages.
            The server will push real-time updates for all subscribed channels.
          </p>
        </Section>

        <Section title="Broker Test" id="broker-test">
          <EndpointCard
            method="POST"
            path="/api/v1/brokers/test"
            color="var(--orange)"
            description="Test a broker connection without saving it. Returns connection status and latency."
            params={[
              { name: "type", type: "string", required: "Yes", description: "Broker type (mt5, binance, etc.)" },
              { name: "credentials", type: "object", required: "Yes", description: "Broker connection credentials" },
            ]}
            curl={`curl -X POST -H "X-API-Key: your-api-key" -H "Content-Type: application/json" -d '{"type":"mt5","credentials":{"host":"localhost","port":443,"account":"12345","password":"****"}}' http://localhost:8000/api/v1/brokers/test`}
            response={JSON.stringify({ status: "success", latency: 45, message: "Connection successful", server: "ICMarkets-Demo" }, null, 2)}
          />
        </Section>

        <Section title="Error Codes" id="error-codes">
          <table>
            <thead>
              <tr>
                <th>Status Code</th>
                <th>Error Code</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><code style={{ color: "var(--red)" }}>400</code></td>
                <td><code>BAD_REQUEST</code></td>
                <td>Invalid request parameters or malformed payload</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>401</code></td>
                <td><code>UNAUTHORIZED</code></td>
                <td>Missing or invalid API key</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>403</code></td>
                <td><code>FORBIDDEN</code></td>
                <td>API key does not have permission for this action</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>404</code></td>
                <td><code>NOT_FOUND</code></td>
                <td>The requested resource was not found</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--orange)" }}>409</code></td>
                <td><code>CONFLICT</code></td>
                <td>Resource already exists or state conflict</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>422</code></td>
                <td><code>UNPROCESSABLE</code></td>
                <td>Request validation failed</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>429</code></td>
                <td><code>RATE_LIMITED</code></td>
                <td>Too many requests, rate limit exceeded</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>500</code></td>
                <td><code>INTERNAL_ERROR</code></td>
                <td>Unexpected server error</td>
              </tr>
              <tr>
                <td><code style={{ color: "var(--red)" }}>503</code></td>
                <td><code>SERVICE_UNAVAILABLE</code></td>
                <td>Service temporarily unavailable (maintenance or overload)</td>
              </tr>
            </tbody>
          </table>
          <p style={{ fontSize: 14, color: "var(--text-muted)" }}>
            All errors return a JSON body with <code>error</code> and <code>message</code> fields.
          </p>
        </Section>

        <Section title="Rate Limiting" id="rate-limiting">
          <p>
            API requests are rate-limited to <strong>60 requests per minute</strong> per API key by default.
            When the limit is exceeded, the API returns a <code>429 Too Many Requests</code> response.
          </p>
          <p style={{ marginTop: 12 }}>Rate limit headers are included in all responses:</p>
          <table>
            <thead>
              <tr>
                <th>Header</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><code>X-RateLimit-Limit</code></td>
                <td>Maximum requests allowed per window</td>
              </tr>
              <tr>
                <td><code>X-RateLimit-Remaining</code></td>
                <td>Requests remaining in the current window</td>
              </tr>
              <tr>
                <td><code>X-RateLimit-Reset</code></td>
                <td>Timestamp when the rate limit window resets</td>
              </tr>
            </tbody>
          </table>
        </Section>

        <div style={{ marginTop: 48, padding: "24px 0", borderTop: "1px solid var(--border)", textAlign: "center", color: "var(--text-muted)", fontSize: 13 }}>
          MJ Trader API Documentation &mdash; Built with Next.js
        </div>
      </main>
    </div>
  );
}
