"use client";

import { useState, useMemo } from "react";
import { cn } from "@/lib/utils";
import {
  Crosshair, Search, Filter, ShieldAlert, ShieldCheck, Clock,
  Wallet, TrendingUp, TrendingDown, ExternalLink, X, AlertTriangle,
  ArrowLeft, ChevronDown, Loader2, RefreshCw
} from "lucide-react";
import Link from "next/link";

interface ScannedToken {
  symbol: string;
  name: string;
  chain: "SOL" | "ETH" | "BSC" | "BASE";
  address: string;
  liquidity: string;
  liquidityUSD: number;
  holders: number;
  age: string;
  ageMinutes: number;
  riskScore: number;
  isHoneypot: boolean;
  price: number;
  change5m: number;
  volume24h: string;
  marketCap: string;
}

const MOCK_TOKENS: ScannedToken[] = [
  { symbol: "PEPE2", name: "Pepe 2.0", chain: "ETH", address: "0x742d35Cc6634C0532925a3b844Bc9e7595f2bD18", liquidity: "$1.2M", liquidityUSD: 1200000, holders: 3421, age: "12m ago", ageMinutes: 12, riskScore: 18, isHoneypot: false, price: 0.00001523, change5m: 12.4, volume24h: "$12.4M", marketCap: "$18.4M" },
  { symbol: "DOGE2", name: "Doge 2.0", chain: "SOL", address: "7nYB3wKdPzHEEaJ4SLk2pDdTzqRNnJx8T8fXCbvPump", liquidity: "$890K", liquidityUSD: 890000, holders: 1287, age: "30m ago", ageMinutes: 30, riskScore: 42, isHoneypot: false, price: 0.003427, change5m: -5.2, volume24h: "$8.2M", marketCap: "$6.2M" },
  { symbol: "SAMBO", name: "Sambo Inu", chain: "BSC", address: "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984", liquidity: "$456K", liquidityUSD: 456000, holders: 567, age: "4h ago", ageMinutes: 240, riskScore: 72, isHoneypot: true, price: 0.0000001247, change5m: -24.5, volume24h: "$1.2M", marketCap: "$890K" },
  { symbol: "NEKO", name: "Neko Swap", chain: "ETH", address: "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F123", liquidity: "$89K", liquidityUSD: 89000, holders: 128, age: "30m ago", ageMinutes: 30, riskScore: 85, isHoneypot: true, price: 0.00000482, change5m: 623.1, volume24h: "$8.9M", marketCap: "$4.2M" },
  { symbol: "GRUMPS", name: "Grumpy Dog", chain: "BASE", address: "0x742d35Cc6634C0532925a3b844Bc9e7595f2bD99", liquidity: "$2.4M", liquidityUSD: 2400000, holders: 2891, age: "2h ago", ageMinutes: 120, riskScore: 22, isHoneypot: false, price: 0.0245, change5m: 8.7, volume24h: "$18.2M", marketCap: "$45.2M" },
  { symbol: "ZIGGY", name: "Ziggy The Cat", chain: "SOL", address: "7nYB3wKdPzHEEaJ4SLk2pDdTzqRNnJx8T8fXCbvPump", liquidity: "$245K", liquidityUSD: 245000, holders: 342, age: "12m ago", ageMinutes: 12, riskScore: 55, isHoneypot: false, price: 0.001847, change5m: 1842.5, volume24h: "$4.2M", marketCap: "$2.1M" },
  { symbol: "RIBBIT", name: "Ribbit Coin", chain: "SOL", address: "GJx8T8fXCbvPump7nYB3wKdPzHEEaJ4SLk2pDdTzqR", liquidity: "$2.1M", liquidityUSD: 2100000, holders: 3421, age: "6h ago", ageMinutes: 360, riskScore: 15, isHoneypot: false, price: 0.00000582, change5m: 187.3, volume24h: "$9.8M", marketCap: "$5.6M" },
  { symbol: "MOONI", name: "Moon Inu", chain: "BSC", address: "0x8f98140a85d5aF5bf1D1762F925BDADdC4201FABC", liquidity: "$78K", liquidityUSD: 78000, holders: 89, age: "45m ago", ageMinutes: 45, riskScore: 92, isHoneypot: true, price: 0.00000000182, change5m: -78.4, volume24h: "$345K", marketCap: "$178K" },
  { symbol: "CHAD", name: "Chad Token", chain: "BASE", address: "0x9f9840a85d5aF5bf1D1762F925BDADdC4201F555", liquidity: "$1.8M", liquidityUSD: 1800000, holders: 2134, age: "3h ago", ageMinutes: 180, riskScore: 28, isHoneypot: false, price: 0.00842, change5m: 32.1, volume24h: "$6.7M", marketCap: "$8.4M" },
  { symbol: "WOOF", name: "Woof Token", chain: "ETH", address: "0xabcdef0a85d5aF5bf1D1762F925BDADdC4201F789", liquidity: "$567K", liquidityUSD: 567000, holders: 876, age: "1h ago", ageMinutes: 60, riskScore: 48, isHoneypot: false, price: 0.0001247, change5m: -3.8, volume24h: "$3.4M", marketCap: "$4.2M" },
];

const CHAINS = ["ALL", "SOL", "ETH", "BSC", "BASE"] as const;

const RISK_COLORS = {
  low: "text-emerald-500 bg-emerald-500/10 border-emerald-500/20",
  medium: "text-amber-500 bg-amber-500/10 border-amber-500/20",
  high: "text-red-500 bg-red-500/10 border-red-500/20",
};

function getRiskLabel(score: number) {
  if (score <= 25) return { label: "Low Risk", color: RISK_COLORS.low };
  if (score <= 60) return { label: "Medium Risk", color: RISK_COLORS.medium };
  return { label: "High Risk", color: RISK_COLORS.high };
}

function formatAddress(addr: string) {
  return `${addr.slice(0, 6)}...${addr.slice(-4)}`;
}

export default function MemeCoinScannerPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [chainFilter, setChainFilter] = useState<"ALL" | "SOL" | "ETH" | "BSC" | "BASE">("ALL");
  const [showHoneypotOnly, setShowHoneypotOnly] = useState(false);
  const [selectedToken, setSelectedToken] = useState<ScannedToken | null>(null);
  const [scanning, setScanning] = useState(false);

  const filteredTokens = useMemo(() => {
    return MOCK_TOKENS.filter((t) => {
      const matchesSearch =
        t.symbol.toLowerCase().includes(searchQuery.toLowerCase()) ||
        t.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        t.address.toLowerCase().includes(searchQuery.toLowerCase());
      const matchesChain = chainFilter === "ALL" || t.chain === chainFilter;
      const matchesHoneypot = showHoneypotOnly ? t.isHoneypot : true;
      return matchesSearch && matchesChain && matchesHoneypot;
    });
  }, [searchQuery, chainFilter, showHoneypotOnly]);

  function handleScan() {
    setScanning(true);
    setTimeout(() => setScanning(false), 2000);
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="shrink-0 border-b border-border bg-card/40 backdrop-blur-sm p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <Link href="/crypto/meme-coins" className="text-muted-foreground hover:text-foreground transition-colors">
                <ArrowLeft className="h-4 w-4" />
              </Link>
              <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
                <Crosshair className="h-6 w-6 text-cyan-400" />
                Token Scanner
              </h1>
            </div>
            <p className="text-sm text-muted-foreground">
              Scan and analyze newly launched meme tokens for honeypots and risk factors.
            </p>
          </div>
          <button
            onClick={handleScan}
            disabled={scanning}
            className="flex items-center gap-2 px-4 py-2.5 bg-primary text-primary-foreground rounded-lg text-sm font-semibold hover:bg-primary/90 transition-colors disabled:opacity-50"
          >
            {scanning ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <RefreshCw className="h-4 w-4" />
            )}
            {scanning ? "Scanning..." : "Rescan"}
          </button>
        </div>

        {/* Search & Filters */}
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[240px] max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <input
              type="text"
              placeholder="Search by symbol, name, or address..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-4 py-2 bg-muted/50 border border-border rounded-lg text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
            />
          </div>

          <div className="flex items-center gap-1 bg-muted/30 border border-border rounded-lg p-1">
            {CHAINS.map((c) => (
              <button
                key={c}
                onClick={() => setChainFilter(c)}
                className={cn(
                  "px-3 py-1.5 rounded-md text-xs font-medium transition-all",
                  chainFilter === c
                    ? "bg-primary/10 text-primary shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                {c === "ALL" ? "All" : c}
              </button>
            ))}
          </div>

          <button
            onClick={() => setShowHoneypotOnly(!showHoneypotOnly)}
            className={cn(
              "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-all",
              showHoneypotOnly
                ? "bg-red-500/10 border-red-500/30 text-red-400"
                : "bg-muted/30 border-border text-muted-foreground hover:text-foreground"
            )}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Honeypots Only
            {showHoneypotOnly && <X className="h-3 w-3" onClick={() => setShowHoneypotOnly(false)} />}
          </button>

          <span className="text-xs text-muted-foreground">
            {filteredTokens.length} result{filteredTokens.length !== 1 ? "s" : ""}
          </span>
        </div>
      </div>

      {/* Results */}
      <div className="flex-1 overflow-y-auto">
        {selectedToken ? (
          <div className="p-6">
            <button
              onClick={() => setSelectedToken(null)}
              className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground mb-4 transition-colors"
            >
              <ArrowLeft className="h-4 w-4" /> Back to results
            </button>
            <TokenDetail token={selectedToken} />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground sticky top-0 bg-background/95 backdrop-blur-sm">
                  <th className="text-left px-4 py-3 font-medium">Token</th>
                  <th className="text-left px-4 py-3 font-medium">Chain</th>
                  <th className="text-left px-4 py-3 font-medium">Address</th>
                  <th className="text-right px-4 py-3 font-medium">Liquidity</th>
                  <th className="text-right px-4 py-3 font-medium">Holders</th>
                  <th className="text-right px-4 py-3 font-medium">Age</th>
                  <th className="text-right px-4 py-3 font-medium">5m Change</th>
                  <th className="text-right px-4 py-3 font-medium">Risk Score</th>
                  <th className="text-center px-4 py-3 font-medium">Honeypot</th>
                  <th className="text-right px-4 py-3 font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredTokens.map((token) => {
                  const risk = getRiskLabel(token.riskScore);
                  return (
                    <tr
                      key={token.address}
                      className="border-b border-border/50 hover:bg-muted/30 transition-colors cursor-pointer"
                      onClick={() => setSelectedToken(token)}
                    >
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <div className="w-7 h-7 rounded-full bg-gradient-to-br from-cyan-500/20 to-cyan-500/5 flex items-center justify-center text-xs font-bold text-cyan-400">
                            {token.symbol.charAt(0)}
                          </div>
                          <div>
                            <div className="font-semibold text-sm">{token.symbol}</div>
                            <div className="text-[10px] text-muted-foreground">{token.name}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <ChainBadge chain={token.chain} />
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-muted-foreground">
                        {formatAddress(token.address)}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs font-medium tabular-nums">
                        {token.liquidity}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums text-muted-foreground">
                        {token.holders.toLocaleString()}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <span className="flex items-center gap-1 justify-end text-xs text-muted-foreground">
                          <Clock className="h-3 w-3" />
                          {token.age}
                        </span>
                      </td>
                      <td className={cn("px-4 py-3 text-right font-mono text-xs font-bold tabular-nums", token.change5m >= 0 ? "text-emerald-500" : "text-red-500")}>
                        {token.change5m >= 0 ? "+" : ""}{token.change5m.toFixed(1)}%
                      </td>
                      <td className="px-4 py-3 text-right">
                        <span className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border", risk.color)}>
                          {token.riskScore}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-center">
                        {token.isHoneypot ? (
                          <span title="Honeypot detected"><ShieldAlert className="h-4 w-4 text-red-500 mx-auto" /></span>
                        ) : (
                          <span title="Safe"><ShieldCheck className="h-4 w-4 text-emerald-500 mx-auto" /></span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={(e) => { e.stopPropagation(); setSelectedToken(token); }}
                          className="text-xs px-2.5 py-1 rounded bg-primary/10 text-primary hover:bg-primary/20 transition-colors font-medium"
                        >
                          Analyze
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {filteredTokens.length === 0 && (
              <div className="text-center py-20 text-muted-foreground">
                <Crosshair className="h-12 w-12 mx-auto mb-3 opacity-40" />
                <p className="text-lg font-medium">No tokens found</p>
                <p className="text-sm mt-1">Try a different search or filter.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ChainBadge({ chain }: { chain: "SOL" | "ETH" | "BSC" | "BASE" }) {
  const colors = {
    SOL: "bg-violet-500/10 text-violet-400 border-violet-500/20",
    ETH: "bg-blue-500/10 text-blue-400 border-blue-500/20",
    BSC: "bg-yellow-500/10 text-yellow-400 border-yellow-500/20",
    BASE: "bg-sky-500/10 text-sky-400 border-sky-500/20",
  };
  return (
    <span className={cn("text-xs px-2 py-0.5 rounded font-medium border", colors[chain])}>
      {chain}
    </span>
  );
}

function TokenDetail({ token }: { token: ScannedToken }) {
  const risk = getRiskLabel(token.riskScore);

  return (
    <div className="max-w-4xl space-y-6">
      {/* Token Header */}
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-full bg-gradient-to-br from-cyan-500/20 to-cyan-500/5 flex items-center justify-center text-xl font-bold text-cyan-400 border border-cyan-500/20">
              {token.symbol.charAt(0)}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-2xl font-bold">{token.symbol}</h2>
                <ChainBadge chain={token.chain} />
              </div>
              <p className="text-sm text-muted-foreground">{token.name}</p>
              <code className="text-xs text-muted-foreground font-mono mt-1 block">{token.address}</code>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className={cn("flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border", risk.color)}>
              {token.isHoneypot ? <ShieldAlert className="h-3.5 w-3.5" /> : <ShieldCheck className="h-3.5 w-3.5" />}
              Risk: {token.riskScore} - {risk.label}
            </span>
            {token.isHoneypot && (
              <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border bg-red-500/10 text-red-400 border-red-500/20">
                <AlertTriangle className="h-3.5 w-3.5" />
                HONEYPOT
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Price</p>
          <p className="text-lg font-bold font-mono tabular-nums">${token.price < 0.001 ? token.price.toFixed(10) : token.price < 1 ? token.price.toFixed(6) : token.price.toFixed(4)}</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Liquidity</p>
          <p className="text-lg font-bold font-mono tabular-nums text-emerald-500">{token.liquidity}</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Holders</p>
          <p className="text-lg font-bold font-mono tabular-nums">{token.holders.toLocaleString()}</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Market Cap</p>
          <p className="text-lg font-bold font-mono tabular-nums">{token.marketCap}</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">24h Volume</p>
          <p className="text-lg font-bold font-mono tabular-nums">{token.volume24h}</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">5m Change</p>
          <p className={cn("text-lg font-bold font-mono tabular-nums", token.change5m >= 0 ? "text-emerald-500" : "text-red-500")}>
            {token.change5m >= 0 ? "+" : ""}{token.change5m.toFixed(1)}%
          </p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Age</p>
          <p className="text-lg font-bold font-mono tabular-nums">{token.age}</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Risk Score</p>
          <div className="flex items-center gap-2">
            <div className="flex-1 h-2 bg-muted rounded-full overflow-hidden">
              <div
                className={cn("h-full rounded-full transition-all", token.riskScore <= 25 ? "bg-emerald-500" : token.riskScore <= 60 ? "bg-amber-500" : "bg-red-500")}
                style={{ width: `${token.riskScore}%` }}
              />
            </div>
            <span className="text-lg font-bold font-mono tabular-nums">{token.riskScore}</span>
          </div>
        </div>
      </div>

      {/* Honeypot Check Details */}
      <div className="bg-card border border-border rounded-xl p-5">
        <h3 className="font-semibold flex items-center gap-2 mb-3">
          <ShieldAlert className="h-4 w-4" />
          Honeypot Analysis
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
            <span className="text-sm text-muted-foreground">Buy Tax</span>
            <span className="text-sm font-medium text-emerald-500">0.0%</span>
          </div>
          <div className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
            <span className="text-sm text-muted-foreground">Sell Tax</span>
            <span className={cn("text-sm font-medium", token.isHoneypot ? "text-red-500" : "text-emerald-500")}>
              {token.isHoneypot ? "100.0%" : "0.0%"}
            </span>
          </div>
          <div className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
            <span className="text-sm text-muted-foreground">Can Sell</span>
            <span className={cn("text-sm font-medium", token.isHoneypot ? "text-red-500" : "text-emerald-500")}>
              {token.isHoneypot ? "No" : "Yes"}
            </span>
          </div>
          <div className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
            <span className="text-sm text-muted-foreground">Liquidity Lock</span>
            <span className={cn("text-sm font-medium", token.riskScore > 60 ? "text-amber-500" : "text-emerald-500")}>
              {token.riskScore > 60 ? "Not Locked" : "Locked"}
            </span>
          </div>
          <div className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
            <span className="text-sm text-muted-foreground">Mint Authority</span>
            <span className={cn("text-sm font-medium", token.riskScore > 50 ? "text-red-500" : "text-emerald-500")}>
              {token.riskScore > 50 ? "Renounced" : "Active"}
            </span>
          </div>
          <div className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
            <span className="text-sm text-muted-foreground">Top 10 Holders</span>
            <span className={cn("text-sm font-medium", token.riskScore > 60 ? "text-red-500" : "text-emerald-500")}>
              {token.riskScore > 60 ? "42.3%" : "8.7%"}
            </span>
          </div>
        </div>
      </div>

      {/* Action Buttons */}
      <div className="flex items-center gap-3">
        <button className="flex items-center gap-2 px-5 py-2.5 bg-primary text-primary-foreground rounded-lg text-sm font-semibold hover:bg-primary/90 transition-colors">
          <TrendingUp className="h-4 w-4" />
          Trade {token.symbol}
        </button>
        <button className="flex items-center gap-2 px-5 py-2.5 bg-muted hover:bg-accent text-foreground rounded-lg text-sm font-medium transition-colors border border-border">
          <ExternalLink className="h-4 w-4" />
          View on Explorer
        </button>
        <button className="flex items-center gap-2 px-5 py-2.5 bg-muted hover:bg-accent text-foreground rounded-lg text-sm font-medium transition-colors border border-border">
          <Wallet className="h-4 w-4" />
          Add to Watchlist
        </button>
      </div>
    </div>
  );
}
