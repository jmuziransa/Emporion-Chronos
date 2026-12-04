import type { SymbolData, Position, Order, AiInsight } from "./types";

export const SYMBOLS: SymbolData[] = [
  { symbol: "BTCUSD", name: "Bitcoin", price: 68420.50, change: 2.34, volume: "32.4B", type: "crypto" },
  { symbol: "ETHUSD", name: "Ethereum", price: 3520.75, change: 1.87, volume: "18.2B", type: "crypto" },
  { symbol: "SOLUSD", name: "Solana", price: 178.25, change: 5.42, volume: "4.8B", type: "crypto" },
  { symbol: "XAUUSD", name: "Gold", price: 2345.80, change: -0.23, volume: "12.1B", type: "commodity" },
  { symbol: "EURUSD", name: "EUR/USD", price: 1.0845, change: 0.12, volume: "89.2B", type: "forex" },
  { symbol: "GBPUSD", name: "GBP/USD", price: 1.2732, change: -0.08, volume: "45.6B", type: "forex" },
  { symbol: "USDJPY", name: "USD/JPY", price: 156.42, change: 0.45, volume: "67.3B", type: "forex" },
  { symbol: "AAPL", name: "Apple Inc", price: 189.52, change: 1.23, volume: "8.9B", type: "stock" },
  { symbol: "NVDA", name: "NVIDIA", price: 924.15, change: 3.67, volume: "42.1B", type: "stock" },
  { symbol: "TSLA", name: "Tesla", price: 175.35, change: -2.14, volume: "15.3B", type: "stock" },
];

export const POSITIONS: Position[] = [
  { id: "pos-1", symbol: "BTCUSD", side: "LONG", size: 0.5, entryPrice: 67200.00, markPrice: 68420.50, pnl: 610.25, pnlPercent: 1.82, liquidationPrice: 50400.00 },
  { id: "pos-2", symbol: "ETHUSD", side: "LONG", size: 5, entryPrice: 3450.00, markPrice: 3520.75, pnl: 353.75, pnlPercent: 2.05, liquidationPrice: 2415.00 },
  { id: "pos-3", symbol: "SOLUSD", side: "SHORT", size: 100, entryPrice: 185.00, markPrice: 178.25, pnl: 675.00, pnlPercent: 3.65, liquidationPrice: 277.50 },
];

export const ORDERS: Order[] = [
  { id: "ord-1", symbol: "BTCUSD", side: "BUY", type: "LIMIT", price: 66500.00, amount: 0.25, filled: 0, status: "OPEN", time: "14:32:15" },
  { id: "ord-2", symbol: "ETHUSD", side: "SELL", type: "STOP", price: 3300.00, amount: 2, filled: 0, status: "OPEN", time: "14:28:42" },
  { id: "ord-3", symbol: "XAUUSD", side: "BUY", type: "MARKET", price: 2345.80, amount: 1, filled: 1, status: "FILLED", time: "14:25:10" },
];

export const AI_INSIGHTS: AiInsight[] = [
  { id: "ai-1", type: "SIGNAL", title: "Bullish Divergence", description: "RSI divergence on BTC 4H timeframe suggests potential reversal", confidence: 78, timestamp: "2 min ago" },
  { id: "ai-2", type: "PATTERN", title: "ICT Order Block", description: "Fresh bullish order block identified at $67,200-$67,500", confidence: 85, timestamp: "5 min ago" },
  { id: "ai-3", type: "RISK", title: "High Volatility", description: "Expected volatility increase due to upcoming Fed announcement", confidence: 92, timestamp: "12 min ago" },
  { id: "ai-4", type: "OPPORTUNITY", title: "Arb Opportunity", description: "Price discrepancy between spot and futures: 0.15% spread", confidence: 65, timestamp: "18 min ago" },
];

export function generateChartData() {
  const data = [];
  let time = new Date("2024-01-01").getTime();
  let currentPrice = 45000;
  for (let i = 0; i < 200; i++) {
    const volatility = currentPrice * 0.015;
    const open = currentPrice;
    const high = open + Math.random() * volatility;
    const low = open - Math.random() * volatility;
    const close = low + Math.random() * (high - low);

    data.push({
      time: new Date(time).toISOString().split('T')[0]!,
      open,
      high,
      low,
      close,
    });

    currentPrice = close;
    time += 24 * 60 * 60 * 1000;
  }
  return data;
}
