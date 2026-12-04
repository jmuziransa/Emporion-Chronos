"use client";

import { useState, useMemo } from "react";
import { cn } from "@/lib/utils";
import {
  Bot, ArrowLeft, Play, Square, Settings, Clock,
  TrendingUp, Wallet, Copy, Check, ExternalLink, X,
  Loader2, AlertTriangle, Plus, Trash2, Activity,
} from "lucide-react";
import Link from "next/link";

interface SniperConfig {
  enabled: boolean;
  tokenAddress: string;
  buyAmount: string;
  chain: "SOL" | "ETH" | "BSC" | "BASE";
  slippage: string;
  gasMultiplier: string;
  maxWaitSeconds: number;
  antiRug: boolean;
}

interface DCAConfig {
  enabled: boolean;
  targetToken: string;
  intervalMinutes: number;
  amountPerBuy: string;
  chain: "SOL" | "ETH" | "BSC" | "BASE";
  maxBuys: number;
  buysExecuted: number;
  totalInvested: string;
}

interface CopyTradeConfig {
  enabled: boolean;
  walletToFollow: string;
  label: string;
  maxTradeSize: string;
  minTradeSize: string;
  chain: "SOL" | "ETH" | "BSC" | "BASE";
  copySells: boolean;
  slippage: string;
}

interface ActiveAutomation {
  id: string;
  type: "sniper" | "dca" | "copy_trade";
  label: string;
  status: "running" | "paused" | "error" | "completed";
  startedAt: string;
  tradesExecuted: number;
  pnl: number;
  pnlPercent: number;
}

const MOCK_SNIPER: SniperConfig = {
  enabled: false,
  tokenAddress: "",
  buyAmount: "0.5",
  chain: "SOL",
  slippage: "10.0",
  gasMultiplier: "2.0",
  maxWaitSeconds: 30,
  antiRug: true,
};

const MOCK_DCA: DCAConfig = {
  enabled: false,
  targetToken: "",
  intervalMinutes: 60,
  amountPerBuy: "0.1",
  chain: "SOL",
  maxBuys: 12,
  buysExecuted: 0,
  totalInvested: "0",
};

const MOCK_COPY_TRADE: CopyTradeConfig = {
  enabled: false,
  walletToFollow: "",
  label: "",
  maxTradeSize: "1.0",
  minTradeSize: "0.05",
  chain: "SOL",
  copySells: true,
  slippage: "5.0",
};

const ACTIVE_AUTOMATIONS: ActiveAutomation[] = [
  { id: "a1", type: "dca", label: "DCA - PEPE Strategy", status: "running", startedAt: "2h ago", tradesExecuted: 4, pnl: 42.50, pnlPercent: 8.2 },
  { id: "a2", type: "sniper", label: "Sniper - New SOL Launches", status: "paused", startedAt: "12h ago", tradesExecuted: 0, pnl: 0, pnlPercent: 0 },
  { id: "a3", type: "copy_trade", label: "Copy - Whale Alpha", status: "running", startedAt: "6h ago", tradesExecuted: 18, pnl: 284.00, pnlPercent: 15.4 },
  { id: "a4", type: "dca", label: "DCA - BRETT Accumulation", status: "completed", startedAt: "3d ago", tradesExecuted: 24, pnl: -38.40, pnlPercent: -4.8 },
  { id: "a5", type: "sniper", label: "Sniper - ETH Memes", status: "error", startedAt: "1h ago", tradesExecuted: 0, pnl: 0, pnlPercent: 0 },
];

const CHAINS = ["SOL", "ETH", "BSC", "BASE"] as const;

type TabId = "sniper" | "dca" | "copy_trade";

export default function MemeCoinAutomationPage() {
  const [activeTab, setActiveTab] = useState<TabId>("sniper");
  const [sniper, setSniper] = useState<SniperConfig>(MOCK_SNIPER);
  const [dca, setDca] = useState<DCAConfig>(MOCK_DCA);
  const [copyTrade, setCopyTrade] = useState<CopyTradeConfig>(MOCK_COPY_TRADE);
  const [automations, setAutomations] = useState<ActiveAutomation[]>(ACTIVE_AUTOMATIONS);
  const [saving, setSaving] = useState(false);
  const [savedFeedback, setSavedFeedback] = useState(false);

  function handleSave() {
    setSaving(true);
    setTimeout(() => {
      setSaving(false);
      setSavedFeedback(true);
      setTimeout(() => setSavedFeedback(false), 2000);
    }, 1000);
  }

  function toggleAutomation(id: string) {
    setAutomations((prev) =>
      prev.map((a) =>
        a.id === id
          ? { ...a, status: a.status === "running" ? "paused" : "running" as const }
          : a
      )
    );
  }

  const tabs: { id: TabId; label: string; icon: typeof Bot }[] = [
    { id: "sniper", label: "Sniper Bot", icon: Bot },
    { id: "dca", label: "DCA Bot", icon: TrendingUp },
    { id: "copy_trade", label: "Copy Trading", icon: Wallet },
  ];

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="shrink-0 border-b border-border bg-card/40 backdrop-blur-sm p-6">
        <div className="flex items-center gap-2 mb-1">
          <Link href="/crypto/meme-coins" className="text-muted-foreground hover:text-foreground transition-colors">
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Bot className="h-6 w-6 text-amber-400" />
            Automation
          </h1>
        </div>
        <p className="text-sm text-muted-foreground">
          Set up snipers, DCA bots, and copy trading strategies.
        </p>
      </div>

      {/* Tab Navigation */}
      <div className="shrink-0 border-b border-border px-6">
        <div className="flex gap-1">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                "flex items-center gap-2 px-4 py-3 text-sm font-medium border-b-2 transition-all",
                activeTab === tab.id
                  ? "border-amber-400 text-foreground"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              )}
            >
              <tab.icon className="h-4 w-4" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Config Panel */}
          <div className="lg:col-span-2 space-y-4">
            {activeTab === "sniper" && (
              <SniperPanel config={sniper} onChange={setSniper} />
            )}
            {activeTab === "dca" && (
              <DCAPanel config={dca} onChange={setDca} />
            )}
            {activeTab === "copy_trade" && (
              <CopyTradePanel config={copyTrade} onChange={setCopyTrade} />
            )}
          </div>

          {/* Active Automations */}
          <div className="lg:col-span-1">
            <div className="bg-card border border-border rounded-xl overflow-hidden">
              <div className="p-4 border-b border-border flex items-center justify-between">
                <h2 className="font-semibold flex items-center gap-2">
                  <Activity className="h-4 w-4 text-amber-400" />
                  Active Automations
                </h2>
                <span className="text-xs text-muted-foreground">{automations.filter(a => a.status === "running").length} running</span>
              </div>
              <div className="divide-y divide-border/50">
                {automations.map((a) => (
                  <div key={a.id} className="px-4 py-3 hover:bg-muted/20 transition-colors">
                    <div className="flex items-center justify-between mb-1">
                      <div className="flex items-center gap-2">
                        <div className={cn(
                          "w-7 h-7 rounded-lg flex items-center justify-center text-[10px] font-bold",
                          a.type === "sniper" ? "bg-amber-500/10 text-amber-400" :
                          a.type === "dca" ? "bg-emerald-500/10 text-emerald-400" :
                          "bg-cyan-500/10 text-cyan-400"
                        )}>
                          {a.type === "sniper" ? "SN" : a.type === "dca" ? "DC" : "CT"}
                        </div>
                        <div className="min-w-0">
                          <p className="text-sm font-semibold truncate">{a.label}</p>
                          <p className="text-[10px] text-muted-foreground">
                            {a.tradesExecuted} trades | {a.startedAt}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => toggleAutomation(a.id)}
                          className={cn(
                            "p-1.5 rounded transition-colors",
                            a.status === "running"
                              ? "bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20"
                              : "bg-muted/30 text-muted-foreground hover:text-foreground"
                          )}
                          title={a.status === "running" ? "Pause" : "Resume"}
                        >
                          {a.status === "running" ? <Square className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                        </button>
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <StatusIndicator status={a.status} />
                      <span className={cn("text-xs font-bold font-mono tabular-nums", a.pnl >= 0 ? "text-emerald-500" : "text-red-500")}>
                        {a.pnl >= 0 ? "+" : ""}${a.pnl.toFixed(2)} ({a.pnlPercent >= 0 ? "+" : ""}{a.pnlPercent.toFixed(1)}%)
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function StatusIndicator({ status }: { status: "running" | "paused" | "error" | "completed" }) {
  const styles: Record<string, string> = {
    running: "bg-emerald-500",
    paused: "bg-amber-500",
    error: "bg-red-500",
    completed: "bg-blue-500",
  };
  return (
    <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
      <span className={cn("w-1.5 h-1.5 rounded-full", styles[status], status === "running" && "animate-pulse")} />
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
}

// ── Sniper Panel ────────────────────────────────────────────────────────────
function SniperPanel({ config, onChange }: { config: SniperConfig; onChange: (c: SniperConfig) => void }) {
  function update<K extends keyof SniperConfig>(key: K, value: SniperConfig[K]) {
    onChange({ ...config, [key]: value });
  }

  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <h2 className="font-semibold flex items-center gap-2 mb-4">
        <Bot className="h-4 w-4 text-amber-400" />
        Sniper Bot Configuration
      </h2>
      <p className="text-xs text-muted-foreground mb-5">
        Automatically buy newly launched tokens the moment liquidity is added.
      </p>

      <div className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Token Address / Launchpad Filter</label>
          <input
            type="text"
            placeholder="Token address or leave empty for all new launches..."
            value={config.tokenAddress}
            onChange={(e) => update("tokenAddress", e.target.value)}
            className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Chain</label>
            <div className="grid grid-cols-4 gap-1.5">
              {CHAINS.map((c) => (
                <button
                  key={c}
                  onClick={() => update("chain", c)}
                  className={cn(
                    "px-2 py-1.5 rounded text-xs font-medium border transition-all",
                    config.chain === c
                      ? "bg-primary/10 border-primary/30 text-primary"
                      : "bg-muted/30 border-border text-muted-foreground hover:text-foreground"
                  )}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Buy Amount ({config.chain})</label>
            <input
              type="number"
              step="0.1"
              value={config.buyAmount}
              onChange={(e) => update("buyAmount", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Slippage %</label>
            <input
              type="number"
              step="0.5"
              value={config.slippage}
              onChange={(e) => update("slippage", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Gas Multiplier</label>
            <input
              type="number"
              step="0.5"
              value={config.gasMultiplier}
              onChange={(e) => update("gasMultiplier", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Max Wait (sec)</label>
            <input
              type="number"
              value={config.maxWaitSeconds}
              onChange={(e) => update("maxWaitSeconds", parseInt(e.target.value) || 30)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
        </div>

        <div className="flex items-center gap-3 pt-2">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={config.antiRug}
              onChange={(e) => update("antiRug", e.target.checked)}
              className="rounded border-border bg-muted/50 accent-primary"
            />
            <span className="text-sm">Anti-rug check (honeypot + liquidity lock verification)</span>
          </label>
        </div>

        <div className="flex items-center gap-3 pt-3">
          <button
            onClick={() => update("enabled", !config.enabled)}
            className={cn(
              "flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition-all",
              config.enabled
                ? "bg-red-500 text-white hover:bg-red-600"
                : "bg-emerald-500 text-white hover:bg-emerald-600"
            )}
          >
            {config.enabled ? (
              <><Square className="h-4 w-4" /> Stop Sniper</>
            ) : (
              <><Play className="h-4 w-4" /> Start Sniper</>
            )}
          </button>
          <button className="flex items-center gap-2 px-4 py-2.5 bg-muted hover:bg-accent text-foreground rounded-lg text-sm font-medium transition-colors border border-border">
            <Settings className="h-4 w-4" />
            Advanced
          </button>
        </div>
      </div>
    </div>
  );
}

// ── DCA Panel ───────────────────────────────────────────────────────────────
function DCAPanel({ config, onChange }: { config: DCAConfig; onChange: (c: DCAConfig) => void }) {
  function update<K extends keyof DCAConfig>(key: K, value: DCAConfig[K]) {
    onChange({ ...config, [key]: value });
  }

  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <h2 className="font-semibold flex items-center gap-2 mb-4">
        <TrendingUp className="h-4 w-4 text-emerald-400" />
        DCA Bot Configuration
      </h2>
      <p className="text-xs text-muted-foreground mb-5">
        Dollar-cost average into a position over time with automated recurring buys.
      </p>

      <div className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Target Token Address</label>
          <input
            type="text"
            placeholder="Token contract address to accumulate..."
            value={config.targetToken}
            onChange={(e) => update("targetToken", e.target.value)}
            className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Chain</label>
            <div className="grid grid-cols-4 gap-1.5">
              {CHAINS.map((c) => (
                <button
                  key={c}
                  onClick={() => update("chain", c)}
                  className={cn(
                    "px-2 py-1.5 rounded text-xs font-medium border transition-all",
                    config.chain === c
                      ? "bg-primary/10 border-primary/30 text-primary"
                      : "bg-muted/30 border-border text-muted-foreground hover:text-foreground"
                  )}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Amount Per Buy ({config.chain})</label>
            <input
              type="number"
              step="0.01"
              value={config.amountPerBuy}
              onChange={(e) => update("amountPerBuy", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Interval (minutes)</label>
            <input
              type="number"
              value={config.intervalMinutes}
              onChange={(e) => update("intervalMinutes", parseInt(e.target.value) || 60)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Max Buys</label>
            <input
              type="number"
              value={config.maxBuys}
              onChange={(e) => update("maxBuys", parseInt(e.target.value) || 12)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Executed</label>
            <div className="w-full px-3 py-2 bg-muted/30 border border-border rounded-lg text-sm font-mono flex items-center">
              {config.buysExecuted} / {config.maxBuys}
            </div>
          </div>
        </div>

        <div className="p-3 bg-muted/30 rounded-lg flex items-center justify-between">
          <span className="text-sm text-muted-foreground">Total Invested</span>
          <span className="text-sm font-bold font-mono tabular-nums">
            {config.buysExecuted * parseFloat(config.amountPerBuy)} {config.chain}
          </span>
        </div>

        <div className="flex items-center gap-3 pt-3">
          <button
            onClick={() => update("enabled", !config.enabled)}
            className={cn(
              "flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition-all",
              config.enabled
                ? "bg-red-500 text-white hover:bg-red-600"
                : "bg-emerald-500 text-white hover:bg-emerald-600"
            )}
          >
            {config.enabled ? (
              <><Square className="h-4 w-4" /> Stop DCA</>
            ) : (
              <><Play className="h-4 w-4" /> Start DCA</>
            )}
          </button>
          <button className="flex items-center gap-2 px-4 py-2.5 bg-muted hover:bg-accent text-foreground rounded-lg text-sm font-medium transition-colors border border-border">
            <Settings className="h-4 w-4" />
            Advanced
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Copy Trade Panel ────────────────────────────────────────────────────────
function CopyTradePanel({ config, onChange }: { config: CopyTradeConfig; onChange: (c: CopyTradeConfig) => void }) {
  function update<K extends keyof CopyTradeConfig>(key: K, value: CopyTradeConfig[K]) {
    onChange({ ...config, [key]: value });
  }

  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <h2 className="font-semibold flex items-center gap-2 mb-4">
        <Wallet className="h-4 w-4 text-cyan-400" />
        Copy Trading Configuration
      </h2>
      <p className="text-xs text-muted-foreground mb-5">
        Mirror trades from profitable wallets automatically.
      </p>

      <div className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Wallet to Follow</label>
          <input
            type="text"
            placeholder="Enter wallet address to copy..."
            value={config.walletToFollow}
            onChange={(e) => update("walletToFollow", e.target.value)}
            className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Label (optional)</label>
          <input
            type="text"
            placeholder="e.g. Whale Alpha"
            value={config.label}
            onChange={(e) => update("label", e.target.value)}
            className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Chain</label>
            <div className="grid grid-cols-4 gap-1.5">
              {CHAINS.map((c) => (
                <button
                  key={c}
                  onClick={() => update("chain", c)}
                  className={cn(
                    "px-2 py-1.5 rounded text-xs font-medium border transition-all",
                    config.chain === c
                      ? "bg-primary/10 border-primary/30 text-primary"
                      : "bg-muted/30 border-border text-muted-foreground hover:text-foreground"
                  )}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Slippage %</label>
            <input
              type="number"
              step="0.5"
              value={config.slippage}
              onChange={(e) => update("slippage", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Max Trade Size ({config.chain})</label>
            <input
              type="number"
              step="0.1"
              value={config.maxTradeSize}
              onChange={(e) => update("maxTradeSize", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1.5">Min Trade Size ({config.chain})</label>
            <input
              type="number"
              step="0.01"
              value={config.minTradeSize}
              onChange={(e) => update("minTradeSize", e.target.value)}
              className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>
        </div>

        <div className="flex items-center gap-3 pt-2">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={config.copySells}
              onChange={(e) => update("copySells", e.target.checked)}
              className="rounded border-border bg-muted/50 accent-primary"
            />
            <span className="text-sm">Copy sell transactions</span>
          </label>
        </div>

        <div className="flex items-center gap-3 pt-3">
          <button
            onClick={() => update("enabled", !config.enabled)}
            className={cn(
              "flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition-all",
              config.enabled
                ? "bg-red-500 text-white hover:bg-red-600"
                : "bg-emerald-500 text-white hover:bg-emerald-600"
            )}
          >
            {config.enabled ? (
              <><Square className="h-4 w-4" /> Stop Copy Trading</>
            ) : (
              <><Play className="h-4 w-4" /> Start Copy Trading</>
            )}
          </button>
          <button className="flex items-center gap-2 px-4 py-2.5 bg-muted hover:bg-accent text-foreground rounded-lg text-sm font-medium transition-colors border border-border">
            <Settings className="h-4 w-4" />
            Advanced
          </button>
        </div>
      </div>
    </div>
  );
}
