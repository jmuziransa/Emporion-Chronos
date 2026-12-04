"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  Play, History, TrendingUp, TrendingDown, Download,
  BarChart3, Calendar, Clock, Settings, RefreshCw,
  ArrowUpRight, ArrowDownRight, Activity, Target, DollarSign
} from "lucide-react";

interface BacktestResult {
  winRate: number;
  profitFactor: number;
  sharpeRatio: number;
  maxDrawdown: number;
  totalTrades: number;
  totalPnl: number;
  avgWin: number;
  avgLoss: number;
  expectancy: number;
}

const DEMO_RESULT: BacktestResult = {
  winRate: 68.4,
  profitFactor: 1.85,
  sharpeRatio: 1.42,
  maxDrawdown: 8.5,
  totalTrades: 342,
  totalPnl: 12450.80,
  avgWin: 185.40,
  avgLoss: -92.30,
  expectancy: 98.20,
};

function generateEquityCurve() {
  const points = [];
  let equity = 10000;
  for (let i = 0; i < 100; i++) {
    const change = equity * (Math.random() * 0.03 - 0.005);
    equity += change;
    points.push(equity);
  }
  return points;
}

function MiniEquityChart({ data }: { data: number[] }) {
  const max = Math.max(...data);
  const min = Math.min(...data);
  const range = max - min || 1;
  const w = 100;
  const h = 32;
  const points = data.map((v, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - ((v - min) / range) * h;
    return `${x},${y}`;
  }).join(" ");
  return (
    <svg width="100%" height="100%" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="absolute inset-0">
      <defs>
        <linearGradient id="equityGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgb(34,197,94)" stopOpacity="0.15" />
          <stop offset="100%" stopColor="rgb(34,197,94)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <polyline fill="none" stroke="rgb(34,197,94)" strokeWidth="1.5" points={points} />
      <polygon fill="url(#equityGrad)" points={`0,${h} ${points} ${w},${h}`} />
    </svg>
  );
}

export function BacktestView() {
  const [strategy, setStrategy] = useState("ICT Smart Money Concepts");
  const [symbol, setSymbol] = useState("BTCUSD");
  const [timeframe, setTimeframe] = useState("1h");
  const [fromDate, setFromDate] = useState("2024-01-01");
  const [toDate, setToDate] = useState("2024-12-31");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [initialBalance, setInitialBalance] = useState("10000");

  const equityData = generateEquityCurve();

  const handleRun = () => {
    setRunning(true);
    setTimeout(() => {
      setResult(DEMO_RESULT);
      setRunning(false);
    }, 2000);
  };

  return (
    <div className="flex-1 flex overflow-hidden">
      <div className="w-72 border-r border-border flex flex-col bg-card/30">
        <div className="px-3 py-2 border-b border-border">
          <h3 className="text-xs font-semibold flex items-center gap-1.5">
            <Settings className="h-3.5 w-3.5" />
            Backtest Config
          </h3>
        </div>
        <div className="flex-1 overflow-y-auto p-3 space-y-4">
          <div>
            <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">Strategy</label>
            <select value={strategy} onChange={e => setStrategy(e.target.value)}
              className="w-full px-2.5 py-2 bg-muted/50 border border-border rounded text-xs focus:outline-none focus:border-primary/50">
              {["ICT Smart Money Concepts", "ML Momentum Predictor", "Grid Trading v2.1", "Mean Reversion", "Scalper Pro"].map(s => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">Symbol</label>
            <select value={symbol} onChange={e => setSymbol(e.target.value)}
              className="w-full px-2.5 py-2 bg-muted/50 border border-border rounded text-xs focus:outline-none focus:border-primary/50">
              {["BTCUSD", "ETHUSD", "SOLUSD", "XAUUSD", "EURUSD", "SPX"].map(s => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">Timeframe</label>
            <div className="flex flex-wrap gap-1">
              {["1m", "5m", "15m", "1h", "4h", "1d"].map(tf => (
                <button key={tf} onClick={() => setTimeframe(tf)}
                  className={cn("px-2.5 py-1.5 text-[10px] font-medium rounded border transition-colors",
                    timeframe === tf ? "bg-primary/10 border-primary/40 text-primary" : "border-border text-muted-foreground hover:text-foreground")}>
                  {tf}
                </button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">From</label>
              <input type="date" value={fromDate} onChange={e => setFromDate(e.target.value)}
                className="w-full px-2.5 py-2 bg-muted/50 border border-border rounded text-xs focus:outline-none focus:border-primary/50" />
            </div>
            <div>
              <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">To</label>
              <input type="date" value={toDate} onChange={e => setToDate(e.target.value)}
                className="w-full px-2.5 py-2 bg-muted/50 border border-border rounded text-xs focus:outline-none focus:border-primary/50" />
            </div>
          </div>
          <div>
            <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">Initial Balance ($)</label>
            <input type="number" value={initialBalance} onChange={e => setInitialBalance(e.target.value)}
              className="w-full px-2.5 py-2 bg-muted/50 border border-border rounded text-xs font-mono focus:outline-none focus:border-primary/50" />
          </div>
          <div className="border-t border-border pt-3 space-y-2">
            <label className="text-[10px] font-medium text-muted-foreground uppercase block">Advanced</label>
            <div className="flex items-center justify-between text-[10px]">
              <span className="text-muted-foreground">Commission</span>
              <input type="text" defaultValue="0.1" className="w-16 px-2 py-1 bg-muted/50 border border-border rounded text-right font-mono focus:outline-none focus:border-primary/50" />
            </div>
            <div className="flex items-center justify-between text-[10px]">
              <span className="text-muted-foreground">Slippage</span>
              <input type="text" defaultValue="0.5" className="w-16 px-2 py-1 bg-muted/50 border border-border rounded text-right font-mono focus:outline-none focus:border-primary/50" />
            </div>
          </div>
          <button
            onClick={handleRun}
            disabled={running}
            className={cn(
              "w-full py-2.5 rounded text-xs font-semibold flex items-center justify-center gap-2 transition-all",
              running ? "bg-muted text-muted-foreground cursor-wait" : "bg-primary text-primary-foreground hover:bg-primary/90"
            )}
          >
            {running ? (
              <><RefreshCw className="h-3.5 w-3.5 animate-spin" /> Running...</>
            ) : (
              <><Play className="h-3.5 w-3.5" /> Run Backtest</>
            )}
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {!result && !running && (
          <div className="flex items-center justify-center h-full">
            <div className="text-center text-muted-foreground">
              <History className="h-16 w-16 mx-auto mb-4 opacity-30" />
              <p className="text-lg font-medium">Configure your backtest</p>
              <p className="text-sm mt-1">Select a strategy, symbol, and date range then click Run</p>
            </div>
          </div>
        )}

        {running && (
          <div className="flex items-center justify-center h-full">
            <div className="text-center">
              <RefreshCw className="h-12 w-12 mx-auto mb-4 animate-spin text-primary" />
              <p className="text-lg font-medium">Running backtest...</p>
              <p className="text-sm text-muted-foreground mt-1">Simulating {strategy} on {symbol} ({timeframe})</p>
            </div>
          </div>
        )}

        {result && !running && (
          <>
            {/* Summary Cards */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[
                { label: "Total PnL", value: `+$${result.totalPnl.toLocaleString()}`, icon: DollarSign, positive: true },
                { label: "Win Rate", value: `${result.winRate}%`, icon: TrendingUp, positive: result.winRate >= 50 },
                { label: "Profit Factor", value: result.profitFactor.toFixed(2), icon: Activity, positive: result.profitFactor >= 1.5 },
                { label: "Max Drawdown", value: `${result.maxDrawdown}%`, icon: TrendingDown, positive: result.maxDrawdown <= 10 },
              ].map((stat, i) => (
                <div key={i} className="bg-card border border-border rounded-lg p-4 relative overflow-hidden">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[10px] text-muted-foreground uppercase tracking-wider">{stat.label}</span>
                    <stat.icon className={cn("h-4 w-4", stat.positive ? "text-emerald-500" : "text-red-500")} />
                  </div>
                  <div className={cn("text-xl font-bold tabular-nums", stat.positive ? "text-emerald-500" : "text-red-500")}>
                    {stat.value}
                  </div>
                </div>
              ))}
            </div>

            {/* Equity Curve */}
            <div className="bg-card border border-border rounded-lg p-4">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold flex items-center gap-2">
                  <BarChart3 className="h-4 w-4 text-primary" />
                  Equity Curve
                </h3>
                <div className="flex items-center gap-4 text-[10px] text-muted-foreground">
                  <span>Start: $10,000</span>
                  <span>End: ${(10000 + result.totalPnl).toLocaleString()}</span>
                  <span>Return: <span className="text-emerald-500">+{(result.totalPnl / 10000 * 100).toFixed(1)}%</span></span>
                </div>
              </div>
              <div className="h-48 bg-muted/20 rounded-lg relative overflow-hidden">
                <MiniEquityChart data={equityData} />
              </div>
            </div>

            {/* Detailed Metrics */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[
                { label: "Total Trades", value: result.totalTrades.toString() },
                { label: "Sharpe Ratio", value: result.sharpeRatio.toFixed(2) },
                { label: "Avg Win", value: `+$${result.avgWin.toFixed(2)}`, positive: true },
                { label: "Avg Loss", value: `-$${Math.abs(result.avgLoss).toFixed(2)}`, positive: false },
                { label: "Expectancy", value: `$${result.expectancy.toFixed(2)}`, positive: result.expectancy > 0 },
                { label: "Win/Loss Ratio", value: Math.abs(result.avgWin / result.avgLoss).toFixed(2) },
              ].map((stat, i) => (
                <div key={i} className="bg-card border border-border rounded-lg p-3">
                  <div className="text-[10px] text-muted-foreground uppercase tracking-wider mb-1">{stat.label}</div>
                  <div className={cn("text-base font-bold tabular-nums", "positive" in stat ? stat.positive ? "text-emerald-500" : "text-red-500" : "")}>
                    {stat.value}
                  </div>
                </div>
              ))}
            </div>

            {/* Actions */}
            <div className="flex items-center gap-3 pt-2">
              <button className="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg text-xs font-semibold hover:bg-primary/90 transition-colors">
                <RefreshCw className="h-3.5 w-3.5" />
                Optimize
              </button>
              <button className="flex items-center gap-2 px-4 py-2 bg-muted/50 hover:bg-muted text-foreground rounded-lg text-xs font-medium border border-border transition-colors">
                <Download className="h-3.5 w-3.5" />
                Export Report
              </button>
              <button className="flex items-center gap-2 px-4 py-2 bg-muted/50 hover:bg-muted text-foreground rounded-lg text-xs font-medium border border-border transition-colors">
                <BarChart3 className="h-3.5 w-3.5" />
                View Trades
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
