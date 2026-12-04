"use client";

import { useState, useMemo } from "react";
import { cn } from "@/lib/utils";
import {
  Zap, ArrowLeft, TrendingUp, TrendingDown, Clock, ArrowRight,
  Settings, Send, Copy, Check, ExternalLink, X, AlertTriangle,
  Loader2, RefreshCw, Play, DollarSign, Fuel,
} from "lucide-react";
import Link from "next/link";

interface ActiveTrade {
  id: string;
  token: string;
  tokenName: string;
  chain: string;
  type: "buy" | "sell";
  amount: string;
  usdValue: number;
  price: number;
  pnl: number;
  pnlPercent: number;
  timestamp: string;
  status: "pending" | "executed" | "failed";
}

interface RecentTx {
  hash: string;
  token: string;
  type: "buy" | "sell";
  amount: string;
  price: number;
  timestamp: string;
  status: "confirmed" | "pending" | "failed";
}

const ACTIVE_TRADES: ActiveTrade[] = [
  { id: "t1", token: "DOGE2", tokenName: "Doge 2.0", chain: "SOL", type: "buy", amount: "125,000", usdValue: 425, price: 0.0034, pnl: 12.75, pnlPercent: 3.0, timestamp: "2m ago", status: "executed" },
  { id: "t2", token: "PEPE2", tokenName: "Pepe 2.0", chain: "ETH", type: "buy", amount: "5,000,000", usdValue: 76, price: 0.00001523, pnl: -4.56, pnlPercent: -6.0, timestamp: "15m ago", status: "executed" },
  { id: "t3", token: "GRUMPS", tokenName: "Grumpy Dog", chain: "BASE", type: "sell", amount: "10,000", usdValue: 245, price: 0.0245, pnl: 36.75, pnlPercent: 15.0, timestamp: "1h ago", status: "executed" },
  { id: "t4", token: "ZIGGY", tokenName: "Ziggy The Cat", chain: "SOL", type: "buy", amount: "50,000", usdValue: 92, price: 0.001847, pnl: 0, pnlPercent: 0, timestamp: "30s ago", status: "pending" },
];

const RECENT_TXS: RecentTx[] = [
  { hash: "0x7a3b...f91c", token: "DOGE2", type: "buy", amount: "125,000", price: 0.0034, timestamp: "2m ago", status: "confirmed" },
  { hash: "0x4d8e...b23a", token: "PEPE2", type: "buy", amount: "5,000,000", price: 0.00001523, timestamp: "15m ago", status: "confirmed" },
  { hash: "0x9f1c...47de", token: "GRUMPS", type: "sell", amount: "10,000", price: 0.0245, timestamp: "1h ago", status: "confirmed" },
  { hash: "0x3b7a...ee12", token: "SAMBO", type: "buy", amount: "2,000,000", price: 0.0000001247, timestamp: "2h ago", status: "failed" },
  { hash: "0x8d2e...aa34", token: "NEKO", type: "sell", amount: "500,000", price: 0.00000482, timestamp: "3h ago", status: "confirmed" },
  { hash: "0x1c5f...bb78", token: "RIBBIT", type: "buy", amount: "100,000", price: 0.00000582, timestamp: "4h ago", status: "confirmed" },
];

const CHAINS = ["SOL", "ETH", "BSC", "BASE"] as const;

export default function MemeCoinTradingPage() {
  const [tokenAddress, setTokenAddress] = useState("");
  const [buyAmount, setBuyAmount] = useState("0.1");
  const [chainForBuy, setChainForBuy] = useState<"SOL" | "ETH" | "BSC" | "BASE">("SOL");
  const [slippage, setSlippage] = useState("5.0");
  const [gasMultiplier, setGasMultiplier] = useState("1.0");
  const [executing, setExecuting] = useState(false);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);

  function copyHash(hash: string) {
    navigator.clipboard.writeText(hash).catch(() => {});
    setCopiedHash(hash);
    setTimeout(() => setCopiedHash(null), 2000);
  }

  function handleQuickBuy() {
    if (!tokenAddress.trim()) return;
    setExecuting(true);
    setTimeout(() => {
      setExecuting(false);
      setTokenAddress("");
    }, 2500);
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="shrink-0 border-b border-border bg-card/40 backdrop-blur-sm p-6">
        <div className="flex items-center gap-2 mb-1">
          <Link href="/crypto/meme-coins" className="text-muted-foreground hover:text-foreground transition-colors">
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Zap className="h-6 w-6 text-emerald-400" />
            Quick Trade
          </h1>
        </div>
        <p className="text-sm text-muted-foreground">
          Execute meme coin trades with slippage control and gas optimization.
        </p>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: Quick Buy Panel */}
          <div className="lg:col-span-1 space-y-4">
            <div className="bg-card border border-border rounded-xl p-5">
              <h2 className="font-semibold flex items-center gap-2 mb-4">
                <Play className="h-4 w-4 text-emerald-400" />
                Quick Buy
              </h2>

              <div className="space-y-4">
                {/* Token Address */}
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1.5">Token Address</label>
                  <input
                    type="text"
                    placeholder="Enter token contract address..."
                    value={tokenAddress}
                    onChange={(e) => setTokenAddress(e.target.value)}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
                  />
                </div>

                {/* Chain Select */}
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1.5">Chain</label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {CHAINS.map((c) => (
                      <button
                        key={c}
                        onClick={() => setChainForBuy(c)}
                        className={cn(
                          "px-2 py-1.5 rounded text-xs font-medium border transition-all",
                          chainForBuy === c
                            ? "bg-primary/10 border-primary/30 text-primary"
                            : "bg-muted/30 border-border text-muted-foreground hover:text-foreground"
                        )}
                      >
                        {c}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Amount */}
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1.5">
                    Amount ({chainForBuy === "SOL" ? "SOL" : "ETH"})
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={buyAmount}
                    onChange={(e) => setBuyAmount(e.target.value)}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
                  />
                </div>

                {/* Slippage + Gas */}
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1.5">Slippage %</label>
                    <input
                      type="number"
                      step="0.1"
                      value={slippage}
                      onChange={(e) => setSlippage(e.target.value)}
                      className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1.5">Gas Multiplier</label>
                    <input
                      type="number"
                      step="0.1"
                      value={gasMultiplier}
                      onChange={(e) => setGasMultiplier(e.target.value)}
                      className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
                    />
                  </div>
                </div>

                {/* Estimate */}
                <div className="p-3 bg-muted/30 rounded-lg space-y-1.5">
                  <div className="flex justify-between text-xs">
                    <span className="text-muted-foreground">Expected Receive</span>
                    <span className="font-medium font-mono">
                      ~{chainForBuy === "SOL" ? (parseFloat(buyAmount) * 300).toLocaleString() : (parseFloat(buyAmount) * 50000).toLocaleString()} tokens
                    </span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span className="text-muted-foreground">Network Cost</span>
                    <span className="font-medium font-mono">{chainForBuy === "SOL" ? "0.000005 SOL" : "0.003 ETH"}</span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span className="text-muted-foreground">Price Impact</span>
                    <span className="font-medium text-amber-500 font-mono">~2.4%</span>
                  </div>
                </div>

                <button
                  onClick={handleQuickBuy}
                  disabled={!tokenAddress.trim() || executing}
                  className={cn(
                    "w-full flex items-center justify-center gap-2 py-3 rounded-lg text-sm font-semibold transition-all",
                    tokenAddress.trim() && !executing
                      ? "bg-emerald-500 text-white hover:bg-emerald-600 shadow-sm"
                      : "bg-muted text-muted-foreground cursor-not-allowed"
                  )}
                >
                  {executing ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Zap className="h-4 w-4" />
                  )}
                  {executing ? "Executing..." : "Execute Buy"}
                </button>
              </div>
            </div>

            {/* Slippage Presets */}
            <div className="bg-card border border-border rounded-xl p-4">
              <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-2">Slippage Presets</h3>
              <div className="grid grid-cols-3 gap-2">
                {["1.0", "3.0", "5.0", "10.0", "15.0", "25.0"].map((s) => (
                  <button
                    key={s}
                    onClick={() => setSlippage(s)}
                    className={cn(
                      "px-2 py-1.5 rounded text-xs font-medium border transition-all",
                      slippage === s
                        ? "bg-primary/10 border-primary/30 text-primary"
                        : "bg-muted/30 border-border text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {s}%
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Right: Active Trades + Recent */}
          <div className="lg:col-span-2 space-y-4">
            {/* Active Trades */}
            <div className="bg-card border border-border rounded-xl overflow-hidden">
              <div className="p-4 border-b border-border flex items-center justify-between">
                <h2 className="font-semibold flex items-center gap-2">
                  <RefreshCw className="h-4 w-4 text-emerald-400" />
                  Active Trades
                </h2>
                <span className="text-xs text-muted-foreground">{ACTIVE_TRADES.filter(t => t.status === "executed").length} active</span>
              </div>
              <div className="divide-y divide-border/50">
                {ACTIVE_TRADES.map((trade) => (
                  <div key={trade.id} className="px-4 py-3 hover:bg-muted/20 transition-colors">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className={cn("w-8 h-8 rounded-lg flex items-center justify-center text-xs font-bold", trade.type === "buy" ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400")}>
                          {trade.type === "buy" ? "B" : "S"}
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-sm">{trade.token}</span>
                            <span className="text-[10px] px-1.5 py-0.5 rounded font-medium bg-muted/30 text-muted-foreground">{trade.chain}</span>
                          </div>
                          <p className="text-xs text-muted-foreground">{trade.tokenName}</p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="text-sm font-semibold font-mono tabular-nums">${trade.usdValue.toFixed(2)}</p>
                        <div className="flex items-center gap-1.5 justify-end">
                          <span className="text-xs font-medium font-mono tabular-nums">{trade.amount} {trade.token}</span>
                          <span className={cn("text-xs font-bold font-mono tabular-nums", trade.pnl >= 0 ? "text-emerald-500" : "text-red-500")}>
                            {trade.pnl >= 0 ? "+" : ""}${trade.pnl.toFixed(2)} ({trade.pnlPercent >= 0 ? "+" : ""}{trade.pnlPercent.toFixed(1)}%)
                          </span>
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center justify-between mt-1.5">
                      <span className="flex items-center gap-1 text-[10px] text-muted-foreground">
                        <Clock className="h-3 w-3" />
                        {trade.timestamp}
                      </span>
                      <StatusBadge status={trade.status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Recent Transactions */}
            <div className="bg-card border border-border rounded-xl overflow-hidden">
              <div className="p-4 border-b border-border flex items-center justify-between">
                <h2 className="font-semibold flex items-center gap-2">
                  <Send className="h-4 w-4" />
                  Recent Transactions
                </h2>
                <span className="text-xs text-muted-foreground">{RECENT_TXS.length} total</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-xs text-muted-foreground">
                      <th className="text-left px-4 py-2.5 font-medium">Tx Hash</th>
                      <th className="text-left px-4 py-2.5 font-medium">Token</th>
                      <th className="text-center px-4 py-2.5 font-medium">Type</th>
                      <th className="text-right px-4 py-2.5 font-medium">Amount</th>
                      <th className="text-right px-4 py-2.5 font-medium">Price</th>
                      <th className="text-right px-4 py-2.5 font-medium">Time</th>
                      <th className="text-center px-4 py-2.5 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {RECENT_TXS.map((tx) => (
                      <tr key={tx.hash} className="border-b border-border/50 hover:bg-muted/30 transition-colors">
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-1.5">
                            <code className="text-xs font-mono text-muted-foreground">{tx.hash}</code>
                            <button onClick={() => copyHash(tx.hash)} className="text-muted-foreground hover:text-foreground transition-colors">
                              {copiedHash === tx.hash ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
                            </button>
                          </div>
                        </td>
                        <td className="px-4 py-3 font-semibold">{tx.token}</td>
                        <td className="px-4 py-3 text-center">
                          <span className={cn("text-xs px-1.5 py-0.5 rounded font-medium", tx.type === "buy" ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400")}>
                            {tx.type.toUpperCase()}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">{tx.amount}</td>
                        <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">${tx.price < 0.001 ? tx.price.toFixed(10) : tx.price.toFixed(6)}</td>
                        <td className="px-4 py-3 text-right text-xs text-muted-foreground">{tx.timestamp}</td>
                        <td className="px-4 py-3 text-center">
                          <TxStatusBadge status={tx.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: "pending" | "executed" | "failed" }) {
  const styles = {
    pending: "bg-amber-500/10 text-amber-400",
    executed: "bg-emerald-500/10 text-emerald-400",
    failed: "bg-red-500/10 text-red-400",
  };
  return (
    <span className={cn("text-[10px] px-1.5 py-0.5 rounded font-medium", styles[status])}>
      {status.toUpperCase()}
    </span>
  );
}

function TxStatusBadge({ status }: { status: "confirmed" | "pending" | "failed" }) {
  const styles = {
    confirmed: "text-emerald-500",
    pending: "text-amber-500",
    failed: "text-red-500",
  };
  return (
    <span className={cn("text-xs font-medium flex items-center gap-1 justify-center", styles[status])}>
      {status === "confirmed" ? <Check className="h-3 w-3" /> : status === "pending" ? <Loader2 className="h-3 w-3 animate-spin" /> : <X className="h-3 w-3" />}
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
}
