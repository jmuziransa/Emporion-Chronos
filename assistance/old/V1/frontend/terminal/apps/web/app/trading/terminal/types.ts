export interface SymbolData {
  symbol: string;
  name: string;
  price: number;
  change: number;
  volume: string;
  type: "crypto" | "forex" | "stock" | "commodity";
}

export interface Position {
  id: string;
  symbol: string;
  side: "LONG" | "SHORT";
  size: number;
  entryPrice: number;
  markPrice: number;
  pnl: number;
  pnlPercent: number;
  liquidationPrice?: number;
}

export interface Order {
  id: string;
  symbol: string;
  side: "BUY" | "SELL";
  type: "LIMIT" | "MARKET" | "STOP" | "STOP_LIMIT";
  price: number;
  amount: number;
  filled: number;
  status: "OPEN" | "PARTIAL" | "FILLED" | "CANCELLED";
  time: string;
}

export interface AiInsight {
  id: string;
  type: "SIGNAL" | "PATTERN" | "RISK" | "OPPORTUNITY";
  title: string;
  description: string;
  confidence: number;
  timestamp: string;
}
