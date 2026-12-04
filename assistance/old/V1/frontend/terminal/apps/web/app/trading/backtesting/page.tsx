"use client"

import { useState } from "react"
import { cn } from "@/lib/utils"
import {
  Play,
  Download,
  TrendingUp,
  TrendingDown,
  BarChart3,
  RefreshCw,
  Settings2,
  LineChart,
  Wallet,
  Target,
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
} from "lucide-react"

const strategies = [
  "EMA Crossover",
  "RSI Divergence",
  "MACD Strategy",
  "Bollinger Bands Reversal",
  "Grid Trading",
  "Martingale",
]

const symbols = ["BTC/USD", "ETH/USD", "SOL/USD", "AAPL", "TSLA", "EUR/USD", "GBP/USD"]
const timeframes = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"]

const mockResults = {
  totalPnL: 12450.8,
  totalReturn: 24.5,
  winRate: 62.3,
  profitFactor: 1.87,
  maxDrawdown: -8.2,
  totalTrades: 347,
  winningTrades: 216,
  losingTrades: 131,
  sharpeRatio: 1.42,
  avgWin: 185.4,
  avgLoss: -98.2,
  equityCurve: Array.from({ length: 100 }, (_, i) => ({
    date: `2024-${String(Math.floor(i / 30) + 1).padStart(2, "0")}-${String((i % 30) + 1).padStart(2, "0")}`,
    value: 10000 + i * 120 + Math.sin(i * 0.3) * 800 + (i > 70 ? 2000 : 0),
  })),
  trades: Array.from({ length: 20 }, (_, i) => ({
    id: `T-${String(i + 1).padStart(4, "0")}`,
    symbol: symbols[i % symbols.length],
    side: i % 3 === 0 ? "SELL" : "BUY",
    entry: Math.round(45000 + Math.random() * 5000),
    exit: Math.round(45000 + Math.random() * 5000),
    pnl: Math.round((Math.random() - 0.4) * 500),
    date: `2024-12-${String((i % 28) + 1).padStart(2, "0")}`,
    strategy: strategies[i % strategies.length],
  })),
}

export default function BacktestingPage() {
  const [selectedStrategy, setSelectedStrategy] = useState(strategies[0])
  const [selectedSymbol, setSelectedSymbol] = useState(symbols[0])
  const [selectedTimeframe, setSelectedTimeframe] = useState(timeframes[3])
  const [initialBalance, setInitialBalance] = useState(10000)
  const [startDate, setStartDate] = useState("2024-01-01")
  const [endDate, setEndDate] = useState("2024-12-31")
  const [isRunning, setIsRunning] = useState(false)
  const [results, setResults] = useState<typeof mockResults | null>(null)
  const [showResults, setShowResults] = useState(false)

  const handleRun = () => {
    setIsRunning(true)
    setTimeout(() => {
      setResults(mockResults)
      setShowResults(true)
      setIsRunning(false)
    }, 2500)
  }

  const equityCurveHeight = 240
  const equityCurveWidth = 600
  const equityData = results?.equityCurve ?? mockResults.equityCurve
  const eqMin = Math.min(...equityData.map((d) => d.value)) * 0.98
  const eqMax = Math.max(...equityData.map((d) => d.value)) * 1.02
  const eqRange = eqMax - eqMin
  const eqX = (i: number) => (i / (equityData.length - 1)) * equityCurveWidth
  const eqY = (v: number) => equityCurveHeight - ((v - eqMin) / eqRange) * (equityCurveHeight - 20) - 10
  const eqPath = equityData.map((d, i) => `${i === 0 ? "M" : "L"}${eqX(i)},${eqY(d.value)}`).join(" ")

  const eqColor = results && results.totalPnL >= 0 ? "#22c55e" : "#ef4444"

  return (
    <div className="flex h-full gap-4 p-4">
      <div className="w-80 shrink-0 space-y-4">
        <div className="rounded-lg border bg-card p-4">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <Settings2 className="h-4 w-4" />
            Configuration
          </h2>
          <div className="space-y-3">
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Strategy</label>
              <select
                value={selectedStrategy}
                onChange={(e) => setSelectedStrategy(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5 text-sm"
              >
                {strategies.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Symbol</label>
              <select
                value={selectedSymbol}
                onChange={(e) => setSelectedSymbol(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5 text-sm"
              >
                {symbols.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Timeframe</label>
              <div className="flex flex-wrap gap-1">
                {timeframes.map((tf) => (
                  <button
                    key={tf}
                    onClick={() => setSelectedTimeframe(tf)}
                    className={cn(
                      "rounded px-2 py-1 text-xs font-medium transition-colors",
                      selectedTimeframe === tf
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted hover:bg-muted/80",
                    )}
                  >
                    {tf}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Initial Balance</label>
              <input
                type="number"
                value={initialBalance}
                onChange={(e) => setInitialBalance(Number(e.target.value))}
                className="w-full rounded-md border bg-background px-3 py-1.5 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">Start Date</label>
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">End Date</label>
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                />
              </div>
            </div>
          </div>
        </div>
        <button
          onClick={handleRun}
          disabled={isRunning}
          className={cn(
            "flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition-all",
            isRunning
              ? "cursor-not-allowed bg-muted text-muted-foreground"
              : "bg-primary text-primary-foreground hover:bg-primary/90",
          )}
        >
          {isRunning ? (
            <>
              <RefreshCw className="h-4 w-4 animate-spin" />
              Running...
            </>
          ) : (
            <>
              <Play className="h-4 w-4" />
              Run Backtest
            </>
          )}
        </button>
        {results && (
          <div className="flex gap-2">
            <button className="flex flex-1 items-center justify-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted">
              <Download className="h-4 w-4" />
              Export
            </button>
            <button className="flex flex-1 items-center justify-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted">
              <BarChart3 className="h-4 w-4" />
              Optimize
            </button>
          </div>
        )}
      </div>
      <div className="flex-1 space-y-4">
        {!showResults && !isRunning && (
          <div className="flex h-full items-center justify-center rounded-lg border-2 border-dashed">
            <div className="text-center">
              <LineChart className="mx-auto h-12 w-12 text-muted-foreground/50" />
              <p className="mt-2 text-sm text-muted-foreground">Configure and run a backtest to see results</p>
            </div>
          </div>
        )}
        {isRunning && (
          <div className="flex h-full items-center justify-center rounded-lg border-2 border-dashed">
            <div className="text-center">
              <RefreshCw className="mx-auto h-10 w-10 animate-spin text-primary" />
              <p className="mt-3 text-sm font-medium">Running backtest simulation...</p>
              <p className="text-xs text-muted-foreground">Processing {Math.floor(Math.random() * 500 + 100)} trades</p>
            </div>
          </div>
        )}
        {showResults && results && (
          <>
            <div className="grid grid-cols-4 gap-3">
              <MetricCard
                title="Total P&L"
                value={`${results.totalPnL >= 0 ? "+" : ""}$${results.totalPnL.toLocaleString()}`}
                subtitle={`${results.totalReturn >= 0 ? "+" : ""}${results.totalReturn}% return`}
                icon={results.totalPnL >= 0 ? TrendingUp : TrendingDown}
                color={results.totalPnL >= 0 ? "text-green-500" : "text-red-500"}
              />
              <MetricCard
                title="Win Rate"
                value={`${results.winRate}%`}
                subtitle={`${results.winningTrades}W / ${results.losingTrades}L`}
                icon={Target}
                color="text-blue-500"
              />
              <MetricCard
                title="Profit Factor"
                value={results.profitFactor.toFixed(2)}
                subtitle={`Avg Win $${results.avgWin} / Avg Loss $${results.avgLoss}`}
                icon={Activity}
                color="text-purple-500"
              />
              <MetricCard
                title="Max Drawdown"
                value={`${results.maxDrawdown}%`}
                subtitle={`Sharpe: ${results.sharpeRatio.toFixed(2)}`}
                icon={AlertTriangle}
                color="text-orange-500"
              />
            </div>
            <div className="rounded-lg border bg-card p-4">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                <LineChart className="h-4 w-4" />
                Equity Curve
              </h3>
              <svg viewBox={`0 0 ${equityCurveWidth} ${equityCurveHeight + 20}`} className="w-full" preserveAspectRatio="xMidYMid meet">
                <defs>
                  <linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={eqColor} stopOpacity="0.2" />
                    <stop offset="100%" stopColor={eqColor} stopOpacity="0" />
                  </linearGradient>
                  <clipPath id="eqClip">
                    <rect x="0" y="0" width={equityCurveWidth} height={equityCurveHeight} />
                  </clipPath>
                </defs>
                {[0, 25, 50, 75].map((p) => (
                  <line
                    key={p}
                    x1={eqX(p)}
                    y1="0"
                    x2={eqX(p)}
                    y2={equityCurveHeight}
                    stroke="currentColor"
                    strokeOpacity="0.05"
                    strokeDasharray="4 4"
                  />
                ))}
                <text x="0" y={eqY(eqMax) - 6} fontSize="10" fill="currentColor" fillOpacity="0.4">
                  ${eqMax.toLocaleString()}
                </text>
                <text x="0" y={eqY(eqMin) + 12} fontSize="10" fill="currentColor" fillOpacity="0.4">
                  ${eqMin.toLocaleString()}
                </text>
                <path
                  d={`M0,${equityCurveHeight} ${eqPath} L${equityCurveWidth},${equityCurveHeight} Z`}
                  fill="url(#eqGrad)"
                  clipPath="url(#eqClip)"
                />
                <path d={eqPath} fill="none" stroke={eqColor} strokeWidth="2" clipPath="url(#eqClip)" />
                <circle cx={eqX(equityData.length - 1)} cy={eqY(equityData[equityData.length - 1]?.value ?? 0)} r="3" fill={eqColor} />
              </svg>
            </div>
            <div className="rounded-lg border bg-card">
              <div className="flex items-center justify-between border-b px-4 py-2">
                <h3 className="flex items-center gap-2 text-sm font-semibold">
                  <BarChart3 className="h-4 w-4" />
                  Trade Log
                </h3>
                <span className="text-xs text-muted-foreground">{results.totalTrades} total trades</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b bg-muted/50">
                      <th className="px-3 py-2 text-left font-medium">ID</th>
                      <th className="px-3 py-2 text-left font-medium">Date</th>
                      <th className="px-3 py-2 text-left font-medium">Symbol</th>
                      <th className="px-3 py-2 text-left font-medium">Side</th>
                      <th className="px-3 py-2 text-right font-medium">Entry</th>
                      <th className="px-3 py-2 text-right font-medium">Exit</th>
                      <th className="px-3 py-2 text-right font-medium">P&L</th>
                      <th className="px-3 py-2 text-left font-medium">Strategy</th>
                    </tr>
                  </thead>
                  <tbody>
                    {results.trades.map((trade) => (
                      <tr key={trade.id} className="border-b last:border-0 hover:bg-muted/30">
                        <td className="px-3 py-2 text-muted-foreground">{trade.id}</td>
                        <td className="px-3 py-2">{trade.date}</td>
                        <td className="px-3 py-2 font-medium">{trade.symbol}</td>
                        <td className="px-3 py-2">
                          <span
                            className={cn(
                              "rounded px-1.5 py-0.5 text-xs font-medium",
                              trade.side === "BUY"
                                ? "bg-green-500/10 text-green-500"
                                : "bg-red-500/10 text-red-500",
                            )}
                          >
                            {trade.side}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">${trade.entry}</td>
                        <td className="px-3 py-2 text-right">${trade.exit}</td>
                        <td
                          className={cn(
                            "px-3 py-2 text-right font-medium tabular-nums",
                            trade.pnl >= 0 ? "text-green-500" : "text-red-500",
                          )}
                        >
                          {trade.pnl >= 0 ? "+" : ""}${trade.pnl}
                        </td>
                        <td className="px-3 py-2 text-muted-foreground">{trade.strategy}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function MetricCard({
  title,
  value,
  subtitle,
  icon: Icon,
  color,
}: {
  title: string
  value: string
  subtitle: string
  icon: React.ElementType
  color: string
}) {
  return (
    <div className="rounded-lg border bg-card p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground">{title}</span>
        <Icon className={cn("h-4 w-4", color)} />
      </div>
      <p className={cn("mt-1 text-lg font-bold tabular-nums", color)}>{value}</p>
      <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>
    </div>
  )
}
