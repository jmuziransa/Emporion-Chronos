"use client"

import { useState, useRef, useEffect } from "react"
import { cn } from "@/lib/utils"
import {
  AlertTriangle,
  AlertCircle,
  Info,
  Bug,
  TrendingUp,
  Terminal,
  Download,
  Trash2,
  Pause,
  Play,
  Search,
  Filter,
  ChevronDown,
} from "lucide-react"

type LogLevel = "INFO" | "WARN" | "ERROR" | "DEBUG" | "TRADE"
type LogFilter = LogLevel | "ALL"

interface LogEntry {
  id: string
  timestamp: string
  level: LogLevel
  source: string
  message: string
}

const sources = [
  "StrategyEngine",
  "OrderExecutor",
  "RiskManager",
  "WebSocket",
  "DataFeed",
  "APIGateway",
  "NotificationService",
  "Database",
  "AuthService",
  "BacktestEngine",
  "MarketScanner",
  "PortfolioTracker",
]

const levels: LogLevel[] = ["INFO", "WARN", "ERROR", "DEBUG", "TRADE"]

const logMessages: Record<LogLevel, string[]> = {
  INFO: [
    "System initialized successfully",
    "Market data feed connected",
    "Strategy loaded: EMA Crossover v3.2",
    "Portfolio snapshot saved",
    "Scheduled maintenance check passed",
    "User session authenticated",
    "Database connection pool refreshed",
    "Cache warmed up for 150 symbols",
    "Rate limiter reset for API endpoints",
    "Health check: all services operational",
    "Configuration reloaded from remote",
    "Background task scheduler started",
  ],
  WARN: [
    "Order slippage exceeds threshold: 0.15%",
    "Rate limit approaching: 85/100 requests",
    "Stale market data detected for BTC/USD",
    "Memory usage above 80% threshold",
    "WebSocket reconnection attempt 3/5",
    "API latency spike detected: 450ms",
    "Spread widening on EUR/USD: 2.1 pips",
    "Position size reduced due to risk limits",
    "Cache hit ratio dropped to 72%",
    "Certificate expires in 7 days",
  ],
  ERROR: [
    "Order rejection from exchange: INSUFFICIENT_MARGIN",
    "WebSocket connection timeout after 30s",
    "Failed to fetch historical data for SOL/USD",
    "Authentication token expired",
    "Database write failure: disk quota exceeded",
    "Strategy execution error: division by zero",
    "Invalid order parameters: stop loss exceeds max",
    "API rate limit exceeded: 429 Too Many Requests",
    "Risk check failed: max drawdown limit reached",
    "Deserialization error for market data packet",
  ],
  DEBUG: [
    "Processing bar: BTC/USD 1h 2024-12-15 14:00",
    "Signal calculation: RSI=62.3, MACD=bullish cross",
    "Order book depth: bids=1523, asks=1487",
    "Memory alloc: 256MB for feature cache",
    "Thread pool status: 12 active, 4 idle",
    "GC collection trigger: gen 2, 85ms pause",
    "Replay buffer: 10000 ticks processed",
    "Feature engineering: 24 indicators calculated",
    "Kafka offset commit: partition 3, offset 45201",
    "Tensor shape: [32, 128, 64] for LSTM inference",
  ],
  TRADE: [
    "BUY 0.5 BTC/USD @ $67,450.00 (Limit)",
    "SELL 2.0 ETH/USD @ $3,450.00 (Market)",
    "TP HIT: SOL/USD +$285.40 (Profit: 3.85%)",
    "SL HIT: TSLA -$124.50 (Loss: -2.1%)",
    "Limit order placed: BUY AAPL @ $195.00",
    "Order filled: SELL EUR/USD 10000 units",
    "Partial fill: 0.3/1.0 BTC @ $67,420",
    "Position opened: 5.0 ETH/USD (LONG)",
    "Position closed: 5.0 ETH/USD +$1,240",
    "OCO order triggered: SELL stop + TP limit",
  ],
}

const levelConfig: Record<LogLevel, { icon: React.ElementType; color: string; bgClass: string }> = {
  INFO: { icon: Info, color: "text-blue-500", bgClass: "bg-blue-500/10 text-blue-500 border-blue-500/20" },
  WARN: { icon: AlertTriangle, color: "text-amber-500", bgClass: "bg-amber-500/10 text-amber-500 border-amber-500/20" },
  ERROR: { icon: AlertCircle, color: "text-red-500", bgClass: "bg-red-500/10 text-red-500 border-red-500/20" },
  DEBUG: { icon: Bug, color: "text-purple-500", bgClass: "bg-purple-500/10 text-purple-500 border-purple-500/20" },
  TRADE: { icon: TrendingUp, color: "text-green-500", bgClass: "bg-green-500/10 text-green-500 border-green-500/20" },
}

function generateLogs(): LogEntry[] {
  const logs: LogEntry[] = []
  const now = new Date()
  for (let i = 0; i < 35; i++) {
    const date = new Date(now.getTime() - i * 60000 - Math.random() * 30000)
    const level = levels[Math.floor(Math.random() * levels.length)] as LogLevel
    const msgs = logMessages[level]
    logs.push({
      id: `log-${i}`,
      timestamp: date.toISOString().replace("T", " ").slice(0, 19),
      level,
      source: sources[Math.floor(Math.random() * sources.length)] ?? "system",
      message: msgs[Math.floor(Math.random() * msgs.length)] ?? "",
    })
  }
  return logs.reverse()
}

export default function LogsPage() {
  const [logs, setLogs] = useState<LogEntry[]>(generateLogs)
  const [filterLevel, setFilterLevel] = useState<LogFilter>("ALL")
  const [searchQuery, setSearchQuery] = useState("")
  const [isPaused, setIsPaused] = useState(false)
  const [showLevelDropdown, setShowLevelDropdown] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (isPaused) return
    intervalRef.current = setInterval(() => {
      const level = levels[Math.floor(Math.random() * levels.length)] as LogLevel
      const msgs = logMessages[level]
      const newLog: LogEntry = {
        id: `log-${Date.now()}`,
        timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
        level,
        source: sources[Math.floor(Math.random() * sources.length)] ?? "system",
        message: msgs[Math.floor(Math.random() * msgs.length)] ?? "",
      }
      setLogs((prev) => [...prev.slice(-200), newLog])
    }, 3000)
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
    }
  }, [isPaused])

  useEffect(() => {
    if (!isPaused && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [logs, isPaused])

  const filteredLogs = logs.filter((log) => {
    if (filterLevel !== "ALL" && log.level !== filterLevel) return false
    if (searchQuery && !log.message.toLowerCase().includes(searchQuery.toLowerCase())) return false
    return true
  })

  const handleClear = () => {
    setLogs([])
  }

  const handleExport = () => {
    const text = filteredLogs
      .map((l) => `[${l.timestamp}] [${l.level}] [${l.source}] ${l.message}`)
      .join("\n")
    const blob = new Blob([text], { type: "text/plain" })
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = `system-logs-${new Date().toISOString().slice(0, 10)}.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  const levelCounts = levels.reduce(
    (acc, lv) => {
      acc[lv] = logs.filter((l) => l.level === lv).length
      return acc
    },
    {} as Record<LogLevel, number>,
  )

  return (
    <div className="flex h-full flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-lg font-bold">
          <Terminal className="h-5 w-5" />
          System Logs
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs tabular-nums font-normal">{logs.length} entries</span>
        </h1>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border bg-card p-0.5">
            {([
              { value: "ALL", icon: Terminal },
              { value: "ERROR", icon: AlertCircle },
              { value: "WARN", icon: AlertTriangle },
              { value: "TRADE", icon: TrendingUp },
            ] as const).map(({ value, icon: Icon }) => (
              <button
                key={value}
                onClick={() => setFilterLevel(value as LogFilter)}
                className={cn(
                  "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  filterLevel === value ? "bg-primary text-primary-foreground" : "hover:bg-muted",
                )}
              >
                {value}
              </button>
            ))}
          </div>
          <div className="relative">
            <button
              onClick={() => setShowLevelDropdown(!showLevelDropdown)}
              className="flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-medium hover:bg-muted"
            >
              More
              <ChevronDown className="h-3 w-3" />
            </button>
            {showLevelDropdown && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setShowLevelDropdown(false)} />
                <div className="absolute right-0 top-full z-50 mt-1 w-32 rounded-lg border bg-card p-1 shadow-lg">
                  {levels.map((lv) => (
                    <button
                      key={lv}
                      onClick={() => { setFilterLevel(lv); setShowLevelDropdown(false) }}
                      className={cn(
                        "flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium",
                        filterLevel === lv ? "bg-muted" : "hover:bg-muted/50",
                      )}
                    >
                      <span className={cn("h-1.5 w-1.5 rounded-full", levelConfig[lv].color.replace("text-", "bg-"))} />
                      {lv}
                      <span className="ml-auto text-muted-foreground">{levelCounts[lv]}</span>
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search log messages..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-lg border bg-background py-2 pl-9 pr-3 text-sm"
          />
        </div>
        <button
          onClick={() => setIsPaused(!isPaused)}
          className={cn(
            "flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors",
            isPaused ? "bg-amber-500/10 text-amber-500 border-amber-500/20" : "hover:bg-muted",
          )}
        >
          {isPaused ? <Play className="h-4 w-4" /> : <Pause className="h-4 w-4" />}
          {isPaused ? "Resume" : "Pause"}
        </button>
        <button
          onClick={handleClear}
          className="flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted"
        >
          <Trash2 className="h-4 w-4" />
          Clear
        </button>
        <button
          onClick={handleExport}
          className="flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted"
        >
          <Download className="h-4 w-4" />
          Export
        </button>
      </div>

      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto rounded-lg border bg-card font-mono text-xs leading-relaxed"
      >
        {filteredLogs.length === 0 ? (
          <div className="flex h-full items-center justify-center">
            <div className="text-center">
              <Terminal className="mx-auto h-8 w-8 text-muted-foreground/50" />
              <p className="mt-2 text-sm text-muted-foreground">
                {searchQuery ? "No matching log entries" : "No logs yet"}
              </p>
            </div>
          </div>
        ) : (
          filteredLogs.map((log, i) => {
            const config = levelConfig[log.level]
            const isDuplicate =
              i > 0 && filteredLogs[i - 1]?.level === log.level && filteredLogs[i - 1]?.message === log.message
            return (
              <div
                key={log.id}
                className={cn(
                  "flex items-start gap-3 border-b border-border/40 px-4 py-1.5 transition-colors hover:bg-muted/20",
                  isDuplicate && "opacity-60",
                  log.level === "ERROR" && "bg-red-500/5",
                  log.level === "WARN" && "bg-amber-500/5",
                  log.level === "TRADE" && "bg-green-500/5",
                )}
              >
                <span className="shrink-0 text-[10px] text-muted-foreground tabular-nums">{log.timestamp}</span>
                <span
                  className={cn(
                    "inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium",
                    config.bgClass,
                  )}
                >
                  <config.icon className="h-2.5 w-2.5" />
                  {log.level}
                </span>
                <span className="shrink-0 text-muted-foreground">[{log.source}]</span>
                <span className={cn("flex-1", log.level === "ERROR" && "text-red-400", log.level === "WARN" && "text-amber-400")}>
                  {log.message}
                </span>
              </div>
            )
          })
        )}
        {!isPaused && (
          <div className="flex items-center gap-2 border-t border-border/40 px-4 py-1.5 text-muted-foreground">
            <span className="h-2 w-2 animate-pulse rounded-full bg-green-500" />
            Live
          </div>
        )}
      </div>
    </div>
  )
}
