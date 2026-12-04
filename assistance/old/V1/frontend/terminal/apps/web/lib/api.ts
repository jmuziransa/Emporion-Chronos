const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${endpoint}`, {
    headers: { "Content-Type": "application/json", ...options?.headers },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`API ${res.status}: ${err}`);
  }
  return res.json();
}

export interface HealthResponse {
  status: string;
  version: string;
  uptime: number;
}

export interface Candle {
  symbol: string;
  timeframe: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  timestamp: string;
}

export interface Symbol {
  symbol: string;
  broker: string;
  base: string;
  quote: string;
  active: boolean;
}

export interface Position {
  id: string;
  symbol: string;
  side: "long" | "short";
  size: number;
  entryPrice: number;
  currentPrice: number;
  pnl: number;
  pnlPercent: number;
  timestamp: string;
}

export interface Trade {
  id?: string;
  symbol: string;
  side: "buy" | "sell";
  type: "market" | "limit";
  quantity: number;
  price?: number;
  stopLoss?: number;
  takeProfit?: number;
  status?: string;
  executedPrice?: number;
  executedQuantity?: number;
  timestamp?: string;
}

export interface Strategy {
  id?: string;
  name: string;
  description?: string;
  type: string;
  config: Record<string, unknown>;
  active?: boolean;
  createdAt?: string;
}

export interface Bot {
  id?: string;
  name: string;
  strategyId: string;
  symbol: string;
  timeframe: string;
  config: Record<string, unknown>;
  status?: string;
  createdAt?: string;
}

export interface Alert {
  id?: string;
  symbol: string;
  type: "price" | "indicator" | "condition";
  condition: string;
  value: number;
  message?: string;
  triggered?: boolean;
  createdAt?: string;
}

export interface JournalEntry {
  id?: string;
  symbol?: string;
  type: "note" | "idea" | "review" | "lesson";
  title: string;
  content: string;
  tags?: string[];
  timestamp?: string;
}

export interface SystemStats {
  cpu: number;
  memory: number;
  uptime: number;
  activeConnections: number;
  activeBots: number;
  totalTrades: number;
}

export interface SystemLog {
  timestamp: string;
  level: string;
  module: string;
  message: string;
}

export interface SymbolMapping {
  broker: string;
  brokerSymbol: string;
  internalSymbol: string;
}

export interface IngestionStatus {
  symbol: string;
  timeframe: string;
  lastIngested: string | null;
  status: string;
}

export interface BrokerConfig {
  name: string;
  type: string;
  apiKey: string;
  apiSecret: string;
  endpoint?: string;
  paperTrading?: boolean;
}

export function getHealth(): Promise<HealthResponse> {
  return fetchApi<HealthResponse>("/health");
}

export function getCandles(
  symbol: string,
  timeframe: string,
  broker?: string,
  start?: string,
  end?: string,
  limit?: number
): Promise<Candle[]> {
  const params = new URLSearchParams({ symbol, timeframe });
  if (broker) params.append("broker", broker);
  if (start) params.append("start", start);
  if (end) params.append("end", end);
  if (limit) params.append("limit", String(limit));
  return fetchApi<Candle[]>(`/candles?${params.toString()}`);
}

export function getSymbols(broker?: string): Promise<Symbol[]> {
  const params = broker ? `?broker=${encodeURIComponent(broker)}` : "";
  return fetchApi<Symbol[]>(`/symbols${params}`);
}

export function getPositions(): Promise<Position[]> {
  return fetchApi<Position[]>("/positions");
}

export function getTrades(status?: string, symbol?: string, limit?: number): Promise<Trade[]> {
  const params = new URLSearchParams();
  if (status) params.append("status", status);
  if (symbol) params.append("symbol", symbol);
  if (limit) params.append("limit", String(limit));
  const qs = params.toString();
  return fetchApi<Trade[]>(`/trades${qs ? `?${qs}` : ""}`);
}

export function createTrade(trade: Trade): Promise<Trade> {
  return fetchApi<Trade>("/trades", {
    method: "POST",
    body: JSON.stringify(trade),
  });
}

export function getStrategies(): Promise<Strategy[]> {
  return fetchApi<Strategy[]>("/strategies");
}

export function createStrategy(strategy: Strategy): Promise<Strategy> {
  return fetchApi<Strategy>("/strategies", {
    method: "POST",
    body: JSON.stringify(strategy),
  });
}

export function deployStrategy(id: string): Promise<Strategy> {
  return fetchApi<Strategy>(`/strategies/${id}/deploy`, {
    method: "POST",
  });
}

export function getBots(): Promise<Bot[]> {
  return fetchApi<Bot[]>("/bots");
}

export function createBot(bot: Bot): Promise<Bot> {
  return fetchApi<Bot>("/bots", {
    method: "POST",
    body: JSON.stringify(bot),
  });
}

export function startBot(id: string): Promise<Bot> {
  return fetchApi<Bot>(`/bots/${id}/start`, {
    method: "POST",
  });
}

export function stopBot(id: string): Promise<Bot> {
  return fetchApi<Bot>(`/bots/${id}/stop`, {
    method: "POST",
  });
}

export function getAlerts(): Promise<Alert[]> {
  return fetchApi<Alert[]>("/alerts");
}

export function createAlert(alert: Alert): Promise<Alert> {
  return fetchApi<Alert>("/alerts", {
    method: "POST",
    body: JSON.stringify(alert),
  });
}

export function getJournal(symbol?: string, limit?: number): Promise<JournalEntry[]> {
  const params = new URLSearchParams();
  if (symbol) params.append("symbol", symbol);
  if (limit) params.append("limit", String(limit));
  const qs = params.toString();
  return fetchApi<JournalEntry[]>(`/journal${qs ? `?${qs}` : ""}`);
}

export function createJournalEntry(entry: JournalEntry): Promise<JournalEntry> {
  return fetchApi<JournalEntry>("/journal", {
    method: "POST",
    body: JSON.stringify(entry),
  });
}

export function getSystemStats(): Promise<SystemStats> {
  return fetchApi<SystemStats>("/system/stats");
}

export function getSystemLogs(level?: string, limit?: number): Promise<SystemLog[]> {
  const params = new URLSearchParams();
  if (level) params.append("level", level);
  if (limit) params.append("limit", String(limit));
  const qs = params.toString();
  return fetchApi<SystemLog[]>(`/system/logs${qs ? `?${qs}` : ""}`);
}

export function getSymbolMap(): Promise<SymbolMapping[]> {
  return fetchApi<SymbolMapping[]>("/symbol-map");
}

export function updateSymbolMap(mapping: SymbolMapping): Promise<SymbolMapping> {
  return fetchApi<SymbolMapping>("/symbol-map", {
    method: "POST",
    body: JSON.stringify(mapping),
  });
}

export function triggerRecovery(symbol?: string, timeframe?: string): Promise<{ status: string }> {
  const body: Record<string, string> = {};
  if (symbol) body.symbol = symbol;
  if (timeframe) body.timeframe = timeframe;
  return fetchApi<{ status: string }>("/recovery", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getIngestionStatus(): Promise<IngestionStatus[]> {
  return fetchApi<IngestionStatus[]>("/ingestion/status");
}

export function testBrokerConnection(config: BrokerConfig): Promise<{ success: boolean; message: string }> {
  return fetchApi<{ success: boolean; message: string }>("/brokers/test", {
    method: "POST",
    body: JSON.stringify(config),
  });
}
