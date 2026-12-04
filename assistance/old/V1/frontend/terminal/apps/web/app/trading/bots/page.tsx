"use client";

import React, { useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import {
  Bot,
  Plus,
  Play,
  Square,
  Pencil,
  Trash2,
  FileText,
  TrendingUp,
  TrendingDown,
  Activity,
  Clock,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  ChevronRight,
  ChevronLeft,
  Sparkles,
  Send,
  X,
  Zap,
  Shield,
  Calendar,
  Link2,
  Settings2,
  ToggleLeft,
  ToggleRight,
  Terminal,
  MessageSquare,
  ArrowUpRight,
  ArrowDownRight,
  CircleDot,
} from "lucide-react";

// ── Types ──────────────────────────────────────────────────────────────────────

type BotStatus = "Running" | "Stopped" | "Error" | "Paused" | "Starting";

interface BotData {
  id: string;
  name: string;
  description: string;
  status: BotStatus;
  strategy: string;
  broker: string;
  accountId: string;
  assetClass: string;
  positions: number;
  totalPnl: number;
  winRate: number;
  totalTrades: number;
  runtime: string;
  paperTrading: boolean;
  sparkline: number[];
  maxDrawdown: number;
  lastActivity: string;
}

interface LogEntry {
  timestamp: string;
  level: "INFO" | "WARN" | "ERROR" | "DEBUG" | "TRADE";
  bot: string;
  message: string;
}

interface AiMessage {
  role: "user" | "assistant";
  content: string;
}

// ── Mock Data ──────────────────────────────────────────────────────────────────

const MOCK_BOTS: BotData[] = [
  {
    id: "bot-001",
    name: "BTC Grid Master",
    description: "Bitcoin grid trading on 15m timeframe",
    status: "Running",
    strategy: "Grid Trading v2.1",
    broker: "Binance",
    accountId: "BN-****7842",
    assetClass: "Crypto",
    positions: 4,
    totalPnl: 5280.45,
    winRate: 72,
    totalTrades: 342,
    runtime: "14d 6h 22m",
    paperTrading: false,
    sparkline: [10, 15, 12, 18, 22, 20, 25, 28, 24, 30, 35, 32, 38],
    maxDrawdown: 3.2,
    lastActivity: "2s ago",
  },
  {
    id: "bot-002",
    name: "EUR/USD Scalper",
    description: "High-frequency scalping on M1",
    status: "Running",
    strategy: "Scalper Pro",
    broker: "Exness",
    accountId: "EX-****1205",
    assetClass: "Forex",
    positions: 2,
    totalPnl: 3120.8,
    winRate: 65,
    totalTrades: 1247,
    runtime: "7d 12h 05m",
    paperTrading: false,
    sparkline: [5, 8, 6, 10, 7, 12, 15, 13, 18, 16, 20, 22, 19],
    maxDrawdown: 4.1,
    lastActivity: "5s ago",
  },
  {
    id: "bot-003",
    name: "ETH DCA Bot",
    description: "Dollar-cost averaging into ETH",
    status: "Running",
    strategy: "DCA Standard",
    broker: "Binance",
    accountId: "BN-****3391",
    assetClass: "Crypto",
    positions: 1,
    totalPnl: 1845.2,
    winRate: 58,
    totalTrades: 89,
    runtime: "32d 1h 15m",
    paperTrading: false,
    sparkline: [20, 18, 22, 25, 23, 28, 26, 30, 33, 31, 35, 37, 40],
    maxDrawdown: 8.5,
    lastActivity: "1m ago",
  },
  {
    id: "bot-004",
    name: "ICT Smart Money",
    description: "ICT order block & FVG strategy",
    status: "Stopped",
    strategy: "ICT Smart Money v1.4",
    broker: "MT5",
    accountId: "MT-****6628",
    assetClass: "Forex",
    positions: 0,
    totalPnl: 2204.0,
    winRate: 71,
    totalTrades: 156,
    runtime: "0d 0h 0m",
    paperTrading: false,
    sparkline: [30, 28, 32, 35, 33, 38, 36, 40, 42, 38, 35, 37, 39],
    maxDrawdown: 5.7,
    lastActivity: "2h ago",
  },
  {
    id: "bot-005",
    name: "Mean Rev. Test",
    description: "Testing mean reversion on SPY",
    status: "Running",
    strategy: "Mean Reversion v0.9",
    broker: "MT5",
    accountId: "MT-****8814",
    assetClass: "Stocks",
    positions: 1,
    totalPnl: -412.35,
    winRate: 48,
    totalTrades: 67,
    runtime: "3d 8h 44m",
    paperTrading: true,
    sparkline: [15, 12, 14, 10, 8, 11, 9, 7, 10, 8, 6, 9, 7],
    maxDrawdown: 12.3,
    lastActivity: "30s ago",
  },
  {
    id: "bot-006",
    name: "SOL Momentum",
    description: "Solana momentum breakout strategy",
    status: "Error",
    strategy: "ML Momentum v1.0",
    broker: "Binance",
    accountId: "BN-****5519",
    assetClass: "Crypto",
    positions: 0,
    totalPnl: -588.1,
    winRate: 42,
    totalTrades: 38,
    runtime: "0d 0h 0m",
    paperTrading: false,
    sparkline: [25, 22, 20, 18, 15, 17, 14, 12, 15, 11, 9, 12, 8],
    maxDrawdown: 15.8,
    lastActivity: "45m ago",
  },
];

const MOCK_LOGS: LogEntry[] = [
  { timestamp: "21:17:35.442", level: "TRADE", bot: "BTC Grid Master", message: "BUY 0.012 BTC @ $67,842.50 — Grid level 4 triggered" },
  { timestamp: "21:17:34.118", level: "INFO", bot: "EUR/USD Scalper", message: "Position closed: +$12.40 (1.2 pips) — TP hit on EURUSD M1" },
  { timestamp: "21:17:33.005", level: "DEBUG", bot: "ETH DCA Bot", message: "Next DCA buy scheduled in 3h 22m — target: $3,812.00" },
  { timestamp: "21:17:31.887", level: "WARN", bot: "Mean Rev. Test", message: "Drawdown at 11.8% — approaching max limit (12.3%)" },
  { timestamp: "21:17:30.224", level: "ERROR", bot: "SOL Momentum", message: "WebSocket disconnected: Binance stream timeout — retry 3/5 failed" },
  { timestamp: "21:17:28.991", level: "TRADE", bot: "EUR/USD Scalper", message: "SELL 0.5 lots EURUSD @ 1.08542 — Scalp entry signal confirmed" },
  { timestamp: "21:17:27.456", level: "INFO", bot: "BTC Grid Master", message: "Grid recalibrated: 12 levels between $66,500-$69,200" },
  { timestamp: "21:17:25.112", level: "INFO", bot: "ICT Smart Money", message: "Bot stopped by user — all positions flat" },
  { timestamp: "21:17:22.334", level: "DEBUG", bot: "BTC Grid Master", message: "Order book depth: 245 BTC bid / 189 BTC ask — spread 0.02%" },
  { timestamp: "21:17:20.001", level: "TRADE", bot: "BTC Grid Master", message: "SELL 0.008 BTC @ $68,120.00 — Grid level 6 take-profit" },
  { timestamp: "21:17:18.667", level: "WARN", bot: "SOL Momentum", message: "API rate limit warning: 1180/1200 requests used this minute" },
  { timestamp: "21:17:15.889", level: "INFO", bot: "EUR/USD Scalper", message: "Volatility filter: ATR(14)=8.2 pips — within scalping range" },
];

// ── Helpers ────────────────────────────────────────────────────────────────────

const STATUS_CONFIG: Record<BotStatus, { color: string; bg: string; icon: React.ReactNode }> = {
  Running: { color: "text-emerald-400", bg: "bg-emerald-500/10 border-emerald-500/30", icon: <Activity className="h-3 w-3" /> },
  Stopped: { color: "text-zinc-400", bg: "bg-zinc-500/10 border-zinc-500/30", icon: <Square className="h-3 w-3" /> },
  Error: { color: "text-red-400", bg: "bg-red-500/10 border-red-500/30", icon: <XCircle className="h-3 w-3" /> },
  Paused: { color: "text-amber-400", bg: "bg-amber-500/10 border-amber-500/30", icon: <Clock className="h-3 w-3" /> },
  Starting: { color: "text-blue-400", bg: "bg-blue-500/10 border-blue-500/30", icon: <Zap className="h-3 w-3" /> },
};

const LOG_COLORS: Record<LogEntry["level"], string> = {
  INFO: "text-blue-400",
  WARN: "text-amber-400",
  ERROR: "text-red-400",
  DEBUG: "text-zinc-500",
  TRADE: "text-emerald-400",
};

function MiniSparkline({ data, positive }: { data: number[]; positive: boolean }) {
  const max = Math.max(...data);
  const min = Math.min(...data);
  const range = max - min || 1;
  const w = 80;
  const h = 24;
  const points = data
    .map((v, i) => {
      const x = (i / (data.length - 1)) * w;
      const y = h - ((v - min) / range) * h;
      return `${x},${y}`;
    })
    .join(" ");

  return (
    <svg width={w} height={h} className="flex-shrink-0">
      <polyline
        fill="none"
        stroke={positive ? "#10b981" : "#ef4444"}
        strokeWidth="1.5"
        points={points}
      />
    </svg>
  );
}

// ── Wizard Steps ───────────────────────────────────────────────────────────────

const WIZARD_STEPS = ["Basics", "Strategy", "Broker", "Risk", "Schedule"];

const ASSET_CLASSES = ["Crypto", "Forex", "Stocks", "Commodities", "Indices"];
const STRATEGIES = ["Grid Trading", "DCA", "Scalper", "Mean Reversion", "ICT Smart Money", "ML Momentum"];
const BROKERS = ["Binance", "MT5", "Exness", "Bybit", "Interactive Brokers"];
const SCHEDULES = ["24/7", "Market Hours", "Custom Cron"];

// ── Component ──────────────────────────────────────────────────────────────────

export default function TradingBotsPage() {
  const [showWizard, setShowWizard] = useState(false);
  const [wizardStep, setWizardStep] = useState(0);
  const [showAiPanel, setShowAiPanel] = useState(false);
  const [showLogs, setShowLogs] = useState(true);
  const [bots, setBots] = useState<BotData[]>(MOCK_BOTS);

  // Wizard form state
  const [wizardForm, setWizardForm] = useState({
    name: "",
    description: "",
    assetClass: "Crypto",
    strategy: "Grid Trading",
    broker: "Binance",
    accountId: "",
    maxDrawdown: "10",
    positionSize: "2",
    slDefault: "1.5",
    tpDefault: "3.0",
    schedule: "24/7",
    cronExpression: "",
    paperTrading: true,
  });

  // AI Chat state
  const [aiMessages, setAiMessages] = useState<AiMessage[]>([
    { role: "assistant", content: "Hi! I'm your AI trading assistant. I can help you create and configure bots. What kind of strategy are you looking to deploy?" },
  ]);
  const [aiInput, setAiInput] = useState("");

  useEffect(() => {
    fetch("http://localhost:8000/api/v1/bots")
      .then(r => r.json())
      .then(d => setBots(d.bots || []))
      .catch(() => {});
  }, []);

  const safeBots = Array.isArray(bots) ? bots : [];
  const activeBots = safeBots.filter((b) => b.status === "Running").length;
  const totalPnl = safeBots.reduce((sum, b) => sum + (b.totalPnl || 0), 0);
  const avgWinRate = safeBots.length > 0 ? Math.round(safeBots.reduce((sum, b) => sum + (b.winRate || 0), 0) / safeBots.length) : 0;

  const handleAiSend = () => {
    if (!aiInput.trim()) return;
    const userMsg: AiMessage = { role: "user", content: aiInput };
    const responses = [
      "Based on current market conditions, I'd recommend a Grid Trading bot for BTC with levels between $66,000-$70,000. Want me to configure that?",
      "I've analyzed your portfolio. A DCA strategy on ETH with weekly buys could reduce your average entry by ~8%. Shall I set the parameters?",
      "For forex scalping on EUR/USD, I suggest using the M1 timeframe with a max spread filter of 1.5 pips and ATR-based position sizing. Ready to create?",
    ];
    const assistantMsg: AiMessage = {
      role: "assistant",
      content: responses[aiMessages.length % responses.length] ?? "Let me analyze that for you.",
    };
    setAiMessages((prev) => [...prev, userMsg, assistantMsg]);
    setAiInput("");
  };

  const updateWizardField = (field: string, value: string | boolean) => {
    setWizardForm((prev) => ({ ...prev, [field]: value }));
  };

  return (
    <div className="flex flex-col h-full bg-background text-foreground overflow-hidden">
      {/* ── Header ──────────────────────────────────────────────────────── */}
      <div className="flex-shrink-0 border-b border-border px-6 py-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-3">
            <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
              <Bot className="h-5 w-5 text-primary" />
            </div>
            <div>
              <h1 className="text-lg font-semibold">Trading Bots</h1>
              <p className="text-xs text-muted-foreground">Deploy, monitor, and manage algorithmic trading bots</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowAiPanel(!showAiPanel)}
              className={cn(
                "flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors border",
                showAiPanel
                  ? "bg-purple-500/20 border-purple-500/40 text-purple-300"
                  : "bg-card border-border text-muted-foreground hover:text-foreground hover:border-purple-500/40"
              )}
            >
              <Sparkles className="h-4 w-4" />
              AI Assistant
            </button>
            <button
              onClick={() => {
                setShowWizard(true);
                setWizardStep(0);
              }}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90 transition-colors"
            >
              <Plus className="h-4 w-4" />
              Create Bot
            </button>
          </div>
        </div>

        {/* Stats Bar */}
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-sm text-muted-foreground">Active Bots:</span>
            <span className="text-sm font-semibold tabular-nums">{activeBots}</span>
          </div>
          <div className="h-4 w-px bg-border" />
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground">Total PNL:</span>
            <span className={cn("text-sm font-semibold tabular-nums", totalPnl >= 0 ? "text-emerald-400" : "text-red-400")}>
              {totalPnl >= 0 ? "+" : ""}${Math.abs(totalPnl).toLocaleString("en-US", { minimumFractionDigits: 2 })}
            </span>
          </div>
          <div className="h-4 w-px bg-border" />
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground">Avg Win Rate:</span>
            <span className="text-sm font-semibold tabular-nums">{avgWinRate}%</span>
          </div>
          <div className="h-4 w-px bg-border" />
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground">Total Bots:</span>
            <span className="text-sm font-semibold tabular-nums">{bots.length}</span>
          </div>
        </div>
      </div>

      {/* ── Main Content ────────────────────────────────────────────────── */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left: Bot Grid + Logs */}
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Bot Cards Grid */}
          <div className="flex-1 overflow-y-auto p-6">
            {showWizard && (
              <WizardPanel
                step={wizardStep}
                setStep={setWizardStep}
                form={wizardForm}
                updateField={updateWizardField}
                onClose={() => setShowWizard(false)}
              />
            )}

            <div className="grid grid-cols-1 xl:grid-cols-2 2xl:grid-cols-3 gap-4">
              {safeBots.length === 0 ? (
                <div className="col-span-full flex items-center justify-center py-20 text-muted-foreground">
                  <div className="text-center">
                    <Bot className="h-12 w-12 mx-auto mb-3 opacity-30" />
                    <p className="text-lg font-medium">No bots yet</p>
                    <p className="text-sm mt-1">Create your first trading bot to get started</p>
                  </div>
                </div>
              ) : safeBots.map((bot) => (
                <BotCard key={bot.id} bot={bot} />
              ))}
            </div>
          </div>

          {/* Live Logs Panel */}
          {showLogs && (
            <div className="flex-shrink-0 border-t border-border h-56">
              <div className="flex items-center justify-between px-4 py-2 bg-card/50 border-b border-border">
                <div className="flex items-center gap-2">
                  <Terminal className="h-4 w-4 text-muted-foreground" />
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Live Logs</span>
                  <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                </div>
                <button onClick={() => setShowLogs(false)} className="text-muted-foreground hover:text-foreground">
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="overflow-y-auto h-[calc(100%-2.25rem)] bg-[#0a0a0f] font-mono text-xs p-3 space-y-0.5">
                {MOCK_LOGS.map((log, i) => (
                  <div key={i} className="flex gap-2 leading-5">
                    <span className="text-zinc-600 flex-shrink-0 tabular-nums">{log.timestamp}</span>
                    <span className={cn("flex-shrink-0 w-12 font-semibold", LOG_COLORS[log.level])}>[{log.level.padEnd(5)}]</span>
                    <span className="text-zinc-400 flex-shrink-0">{"<"}{log.bot}{">"}</span>
                    <span className="text-zinc-300">{log.message}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!showLogs && (
            <button
              onClick={() => setShowLogs(true)}
              className="flex-shrink-0 flex items-center gap-2 px-4 py-1.5 border-t border-border text-xs text-muted-foreground hover:text-foreground hover:bg-card/50 transition-colors"
            >
              <Terminal className="h-3.5 w-3.5" />
              Show Live Logs
            </button>
          )}
        </div>

        {/* AI Assistant Panel */}
        {showAiPanel && (
          <div className="w-80 border-l border-border flex flex-col bg-card/30">
            <div className="flex items-center justify-between px-4 py-3 border-b border-border">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-purple-400" />
                <span className="text-sm font-semibold">AI Bot Assistant</span>
              </div>
              <button onClick={() => setShowAiPanel(false)} className="text-muted-foreground hover:text-foreground">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-3 space-y-3">
              {aiMessages.map((msg, i) => (
                <div key={i} className={cn("flex", msg.role === "user" ? "justify-end" : "justify-start")}>
                  <div
                    className={cn(
                      "max-w-[90%] rounded-lg px-3 py-2 text-xs leading-relaxed",
                      msg.role === "user"
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted/50 text-foreground border border-border"
                    )}
                  >
                    {msg.content}
                  </div>
                </div>
              ))}
            </div>
            <div className="p-3 border-t border-border">
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={aiInput}
                  onChange={(e) => setAiInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleAiSend()}
                  placeholder="Ask about bot strategies..."
                  className="flex-1 bg-muted/30 border border-border rounded-lg px-3 py-2 text-xs placeholder:text-muted-foreground focus:outline-none focus:border-purple-500/50"
                />
                <button
                  onClick={handleAiSend}
                  className="p-2 rounded-lg bg-purple-500/20 text-purple-400 hover:bg-purple-500/30 transition-colors"
                >
                  <Send className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Bot Card Component ─────────────────────────────────────────────────────────

const DEFAULT_STATUS = { color: "text-zinc-400", bg: "bg-zinc-500/10 border-zinc-500/30", icon: <Square className="h-3 w-3" /> };

function BotCard({ bot }: { bot: BotData }) {
  const statusCfg = STATUS_CONFIG[bot.status as BotStatus] || DEFAULT_STATUS;
  const isPositive = (bot.totalPnl || 0) >= 0;

  return (
    <div className="bg-card border border-border rounded-lg p-4 hover:border-primary/30 transition-colors group">
      {/* Header */}
      <div className="flex items-start justify-between mb-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <h3 className="text-sm font-semibold truncate">{bot.name}</h3>
            {bot.paperTrading && (
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400 border border-amber-500/30 font-medium">
                PAPER
              </span>
            )}
          </div>
          <p className="text-xs text-muted-foreground truncate">{bot.description}</p>
        </div>
        <span
          className={cn(
            "flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-full border flex-shrink-0 ml-2",
            statusCfg.bg,
            statusCfg.color
          )}
        >
          {statusCfg.icon}
          {bot.status}
        </span>
      </div>

      {/* Info Grid */}
      <div className="grid grid-cols-2 gap-x-4 gap-y-2 mb-3 text-xs">
        <div className="flex items-center gap-1.5">
          <Settings2 className="h-3 w-3 text-muted-foreground" />
          <span className="text-muted-foreground">Strategy:</span>
          <span className="font-medium truncate">{bot.strategy}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <Link2 className="h-3 w-3 text-muted-foreground" />
          <span className="text-muted-foreground">Broker:</span>
          <span className="font-medium">{bot.broker}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <CircleDot className="h-3 w-3 text-muted-foreground" />
          <span className="text-muted-foreground">Positions:</span>
          <span className="font-medium tabular-nums">{bot.positions}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <Clock className="h-3 w-3 text-muted-foreground" />
          <span className="text-muted-foreground">Runtime:</span>
          <span className="font-medium tabular-nums">{bot.runtime}</span>
        </div>
      </div>

      {/* PNL Row */}
      <div className="flex items-center justify-between mb-3 p-2 rounded-md bg-muted/20 border border-border/50">
        <div>
          <div className="text-[10px] text-muted-foreground uppercase tracking-wider mb-0.5">Total PNL</div>
          <div className={cn("text-base font-bold tabular-nums", isPositive ? "text-emerald-400" : "text-red-400")}>
            {isPositive ? "+" : ""}${Math.abs(bot.totalPnl).toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
        </div>
        <MiniSparkline data={bot.sparkline} positive={isPositive} />
        <div className="text-right">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wider mb-0.5">Win Rate</div>
          <div className={cn("text-sm font-semibold tabular-nums", bot.winRate >= 55 ? "text-emerald-400" : bot.winRate >= 45 ? "text-amber-400" : "text-red-400")}>
            {bot.winRate}%
          </div>
        </div>
      </div>

      {/* Stats Row */}
      <div className="flex items-center gap-3 mb-3 text-[11px] text-muted-foreground">
        <span className="tabular-nums">{bot.totalTrades} trades</span>
        <span>•</span>
        <span className="tabular-nums">Max DD: {bot.maxDrawdown}%</span>
        <span>•</span>
        <span>{bot.lastActivity}</span>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-1.5 pt-2 border-t border-border/50">
        {bot.status === "Running" ? (
          <button className="flex items-center gap-1 px-2.5 py-1.5 rounded text-[11px] font-medium bg-red-500/10 text-red-400 hover:bg-red-500/20 border border-red-500/20 transition-colors">
            <Square className="h-3 w-3" />
            Stop
          </button>
        ) : (
          <button className="flex items-center gap-1 px-2.5 py-1.5 rounded text-[11px] font-medium bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20 border border-emerald-500/20 transition-colors">
            <Play className="h-3 w-3" />
            Start
          </button>
        )}
        <button className="flex items-center gap-1 px-2.5 py-1.5 rounded text-[11px] font-medium bg-muted/30 text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors">
          <Pencil className="h-3 w-3" />
          Edit
        </button>
        <button className="flex items-center gap-1 px-2.5 py-1.5 rounded text-[11px] font-medium bg-muted/30 text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors">
          <FileText className="h-3 w-3" />
          Logs
        </button>
        <div className="flex-1" />
        <button className="p-1.5 rounded text-muted-foreground hover:text-red-400 hover:bg-red-500/10 transition-colors">
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}

// ── Wizard Panel Component ─────────────────────────────────────────────────────

function WizardPanel({
  step,
  setStep,
  form,
  updateField,
  onClose,
}: {
  step: number;
  setStep: (s: number) => void;
  form: Record<string, string | boolean>;
  updateField: (field: string, value: string | boolean) => void;
  onClose: () => void;
}) {
  return (
    <div className="mb-6 bg-card border border-primary/30 rounded-xl overflow-hidden">
      {/* Wizard Header */}
      <div className="flex items-center justify-between px-5 py-3 bg-primary/5 border-b border-border">
        <div className="flex items-center gap-3">
          <Plus className="h-4 w-4 text-primary" />
          <span className="text-sm font-semibold">Create New Bot</span>
          <span className="text-xs text-muted-foreground">
            Step {step + 1} of {WIZARD_STEPS.length}
          </span>
        </div>
        <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Step Indicators */}
      <div className="flex items-center px-5 py-3 border-b border-border gap-1">
        {WIZARD_STEPS.map((s, i) => (
          <React.Fragment key={s}>
            <button
              onClick={() => setStep(i)}
              className={cn(
                "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium transition-colors",
                i === step
                  ? "bg-primary text-primary-foreground"
                  : i < step
                  ? "bg-emerald-500/15 text-emerald-400"
                  : "bg-muted/30 text-muted-foreground"
              )}
            >
              {i < step ? <CheckCircle2 className="h-3 w-3" /> : <span className="tabular-nums">{i + 1}</span>}
              {s}
            </button>
            {i < WIZARD_STEPS.length - 1 && <ChevronRight className="h-3 w-3 text-muted-foreground/40" />}
          </React.Fragment>
        ))}
      </div>

      {/* Step Content */}
      <div className="p-5">
        {step === 0 && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Bot Name</label>
              <input
                type="text"
                value={form.name as string}
                onChange={(e) => updateField("name", e.target.value)}
                placeholder="e.g. BTC Grid Master"
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm placeholder:text-muted-foreground/50 focus:outline-none focus:border-primary/50"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Description</label>
              <input
                type="text"
                value={form.description as string}
                onChange={(e) => updateField("description", e.target.value)}
                placeholder="Brief description of this bot"
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm placeholder:text-muted-foreground/50 focus:outline-none focus:border-primary/50"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Asset Class</label>
              <div className="flex flex-wrap gap-2">
                {ASSET_CLASSES.map((ac) => (
                  <button
                    key={ac}
                    onClick={() => updateField("assetClass", ac)}
                    className={cn(
                      "px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors",
                      form.assetClass === ac
                        ? "bg-primary/15 border-primary/40 text-primary"
                        : "bg-muted/20 border-border text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {ac}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Strategy</label>
              <select
                value={form.strategy as string}
                onChange={(e) => updateField("strategy", e.target.value)}
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary/50 appearance-none"
              >
                {STRATEGIES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <div className="p-3 bg-muted/10 border border-border rounded-lg text-xs text-muted-foreground leading-relaxed">
                <strong className="text-foreground">{form.strategy}</strong> — {
                  form.strategy === "Grid Trading" ? "Places buy/sell orders at preset price levels to profit from range-bound markets." :
                  form.strategy === "DCA" ? "Dollar-cost averages into positions at regular intervals regardless of price." :
                  form.strategy === "Scalper" ? "Takes small profits from rapid price movements on low timeframes." :
                  form.strategy === "Mean Reversion" ? "Trades on the assumption that price will revert to its historical mean." :
                  form.strategy === "ICT Smart Money" ? "Uses institutional order flow concepts: order blocks, FVG, and liquidity sweeps." :
                  "Uses machine learning models to predict momentum breakouts."
                }
              </div>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Broker / Exchange</label>
              <select
                value={form.broker as string}
                onChange={(e) => updateField("broker", e.target.value)}
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary/50 appearance-none"
              >
                {BROKERS.map((b) => (
                  <option key={b} value={b}>{b}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Account ID</label>
              <input
                type="text"
                value={form.accountId as string}
                onChange={(e) => updateField("accountId", e.target.value)}
                placeholder="Enter your account ID"
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm placeholder:text-muted-foreground/50 focus:outline-none focus:border-primary/50"
              />
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Max Drawdown %</label>
              <input
                type="number"
                value={form.maxDrawdown as string}
                onChange={(e) => updateField("maxDrawdown", e.target.value)}
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm tabular-nums focus:outline-none focus:border-primary/50"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Position Size %</label>
              <input
                type="number"
                value={form.positionSize as string}
                onChange={(e) => updateField("positionSize", e.target.value)}
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm tabular-nums focus:outline-none focus:border-primary/50"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Default SL %</label>
              <input
                type="number"
                step="0.1"
                value={form.slDefault as string}
                onChange={(e) => updateField("slDefault", e.target.value)}
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm tabular-nums focus:outline-none focus:border-primary/50"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Default TP %</label>
              <input
                type="number"
                step="0.1"
                value={form.tpDefault as string}
                onChange={(e) => updateField("tpDefault", e.target.value)}
                className="w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm tabular-nums focus:outline-none focus:border-primary/50"
              />
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Schedule</label>
              <div className="flex flex-wrap gap-2">
                {SCHEDULES.map((s) => (
                  <button
                    key={s}
                    onClick={() => updateField("schedule", s)}
                    className={cn(
                      "px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors",
                      form.schedule === s
                        ? "bg-primary/15 border-primary/40 text-primary"
                        : "bg-muted/20 border-border text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {s}
                  </button>
                ))}
              </div>
              {form.schedule === "Custom Cron" && (
                <input
                  type="text"
                  value={form.cronExpression as string}
                  onChange={(e) => updateField("cronExpression", e.target.value)}
                  placeholder="*/5 * * * *"
                  className="mt-3 w-full bg-muted/20 border border-border rounded-lg px-3 py-2 text-sm font-mono placeholder:text-muted-foreground/50 focus:outline-none focus:border-primary/50"
                />
              )}
            </div>
            <div>
              <label className="block text-xs font-medium text-muted-foreground mb-1.5">Trading Mode</label>
              <button
                onClick={() => updateField("paperTrading", !form.paperTrading)}
                className={cn(
                  "flex items-center gap-3 p-3 rounded-lg border w-full transition-colors",
                  form.paperTrading
                    ? "bg-amber-500/10 border-amber-500/30"
                    : "bg-emerald-500/10 border-emerald-500/30"
                )}
              >
                {form.paperTrading ? (
                  <ToggleLeft className="h-6 w-6 text-amber-400" />
                ) : (
                  <ToggleRight className="h-6 w-6 text-emerald-400" />
                )}
                <div className="text-left">
                  <div className="text-sm font-medium">
                    {form.paperTrading ? "Paper Trading" : "Live Trading"}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {form.paperTrading ? "Simulated trades — no real money at risk" : "Real money — trades will be executed on your account"}
                  </div>
                </div>
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Wizard Footer */}
      <div className="flex items-center justify-between px-5 py-3 border-t border-border bg-card/50">
        <button
          onClick={() => step > 0 && setStep(step - 1)}
          disabled={step === 0}
          className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-foreground disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          Back
        </button>
        <div className="flex items-center gap-2">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-foreground transition-colors"
          >
            Cancel
          </button>
          {step < WIZARD_STEPS.length - 1 ? (
            <button
              onClick={() => setStep(step + 1)}
              className="flex items-center gap-1 px-4 py-1.5 rounded-lg text-xs font-medium bg-primary text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          ) : (
            <button
              onClick={onClose}
              className="flex items-center gap-1 px-4 py-1.5 rounded-lg text-xs font-medium bg-emerald-600 text-white hover:bg-emerald-500 transition-colors"
            >
              <Zap className="h-3.5 w-3.5" />
              Deploy Bot
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
