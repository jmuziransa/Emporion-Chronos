"use client";

import { useMemo } from "react";
import { cn } from "@/lib/utils";
import {
  BarChart3, ArrowLeft, TrendingUp, TrendingDown, Wallet,
  Users, DollarSign, Activity, Flame, Clock, ExternalLink,
  ArrowUp, ArrowDown, Zap, Globe,
} from "lucide-react";
import Link from "next/link";

interface LiquidityPool {
  token: string;
  name: string;
  chain: string;
  liquidity: string;
  liquidityUSD: number;
  volume24h: string;
  volumeUSD: number;
  change24h: number;
  apr: number;
}

interface SocialToken {
  symbol: string;
  name: string;
  chain: string;
  price: number;
  change1h: number;
  volume24h: string;
  mentions24h: number;
  sentiment: "bullish" | "bearish" | "neutral";
  twitterFollowers: number;
  telegramMembers: number;
}

interface WalletActivity {
  address: string;
  label: string;
  profit: number;
  profitPercent: number;
  trades24h: number;
  mostTraded: string;
  totalInvested: string;
}

const TOP_POOLS: LiquidityPool[] = [
  { token: "DOGE", name: "Dogecoin", chain: "ETH", liquidity: "$12.4M", liquidityUSD: 12400000, volume24h: "$124.5M", volumeUSD: 124500000, change24h: 12.4, apr: 18.5 },
  { token: "SHIB", name: "Shiba Inu", chain: "ETH", liquidity: "$8.2M", liquidityUSD: 8200000, volume24h: "$82.3M", volumeUSD: 82300000, change24h: 8.1, apr: 12.3 },
  { token: "PEPE", name: "Pepe", chain: "ETH", liquidity: "$4.8M", liquidityUSD: 4800000, volume24h: "$42.1M", volumeUSD: 42100000, change24h: -5.2, apr: 8.7 },
  { token: "BONK", name: "Bonk", chain: "SOL", liquidity: "$3.2M", liquidityUSD: 3200000, volume24h: "$38.4M", volumeUSD: 38400000, change24h: 15.7, apr: 22.4 },
  { token: "WIF", name: "dogwifhat", chain: "SOL", liquidity: "$2.8M", liquidityUSD: 2800000, volume24h: "$34.2M", volumeUSD: 34200000, change24h: 24.8, apr: 31.2 },
];

const SOCIAL_TOKENS: SocialToken[] = [
  { symbol: "MOG", name: "Mog Coin", chain: "ETH", price: 0.000002847, change1h: 8.2, volume24h: "$124M", mentions24h: 12450, sentiment: "bullish", twitterFollowers: 142000, telegramMembers: 87000 },
  { symbol: "BRETT", name: "Brett", chain: "BASE", price: 0.1456, change1h: 5.7, volume24h: "$167M", mentions24h: 8930, sentiment: "bullish", twitterFollowers: 89000, telegramMembers: 45000 },
  { symbol: "ZIGGY", name: "Ziggy The Cat", chain: "SOL", price: 0.001847, change1h: 12.4, volume24h: "$4.2M", mentions24h: 3450, sentiment: "bullish", twitterFollowers: 12000, telegramMembers: 8900 },
  { symbol: "NEKO", name: "Neko Swap", chain: "ETH", price: 0.00000482, change1h: -8.5, volume24h: "$8.9M", mentions24h: 2100, sentiment: "bearish", twitterFollowers: 5600, telegramMembers: 3200 },
  { symbol: "SAMBO", name: "Sambo Inu", chain: "BSC", price: 0.0000001247, change1h: -18.3, volume24h: "$1.2M", mentions24h: 890, sentiment: "bearish", twitterFollowers: 3400, telegramMembers: 1800 },
  { symbol: "GRUMPS", name: "Grumpy Dog", chain: "BASE", price: 0.0245, change1h: 3.2, volume24h: "$18.2M", mentions24h: 5670, sentiment: "neutral", twitterFollowers: 34000, telegramMembers: 21000 },
];

const WALLETS: WalletActivity[] = [
  { address: "0x7a3b...f91c", label: "Whale Alpha", profit: 124500, profitPercent: 342.5, trades24h: 12, mostTraded: "PEPE", totalInvested: "$36.4K" },
  { address: "0x4d8e...b23a", label: "Smart Money", profit: 78200, profitPercent: 187.3, trades24h: 8, mostTraded: "DOGE2", totalInvested: "$41.8K" },
  { address: "0x9f1c...47de", label: "Early Buyer", profit: 45300, profitPercent: 523.1, trades24h: 15, mostTraded: "WIF", totalInvested: "$8.7K" },
  { address: "0x3b7a...ee12", label: "New Whale", profit: 22100, profitPercent: 89.4, trades24h: 5, mostTraded: "BRETT", totalInvested: "$24.7K" },
  { address: "0x8d2e...aa34", label: "Bot Alpha", profit: 15800, profitPercent: 412.8, trades24h: 47, mostTraded: "ZIGGY", totalInvested: "$3.8K" },
];

const VOLUME_DATA = [
  { hour: "00:00", sol: 1.2, eth: 2.4, bsc: 0.8, base: 0.4 },
  { hour: "02:00", sol: 0.8, eth: 1.8, bsc: 0.6, base: 0.3 },
  { hour: "04:00", sol: 0.5, eth: 1.2, bsc: 0.4, base: 0.2 },
  { hour: "06:00", sol: 0.7, eth: 1.5, bsc: 0.5, base: 0.3 },
  { hour: "08:00", sol: 1.8, eth: 3.2, bsc: 1.2, base: 0.8 },
  { hour: "10:00", sol: 3.4, eth: 4.8, bsc: 2.1, base: 1.4 },
  { hour: "12:00", sol: 4.2, eth: 5.6, bsc: 2.8, base: 1.9 },
  { hour: "14:00", sol: 5.1, eth: 6.2, bsc: 3.4, base: 2.2 },
  { hour: "16:00", sol: 4.8, eth: 5.9, bsc: 3.1, base: 2.0 },
  { hour: "18:00", sol: 3.6, eth: 4.5, bsc: 2.4, base: 1.5 },
  { hour: "20:00", sol: 2.4, eth: 3.8, bsc: 1.8, base: 1.0 },
  { hour: "22:00", sol: 1.6, eth: 2.8, bsc: 1.0, base: 0.6 },
];

function formatUSD(n: number) {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 0 });
}

export default function MemeCoinAnalyticsPage() {
  const totalLiquidity = TOP_POOLS.reduce((s, p) => s + p.liquidityUSD, 0);
  const totalVolume = TOP_POOLS.reduce((s, p) => s + p.volumeUSD, 0);

  return (
    <div className="flex flex-col h-full overflow-y-auto p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center gap-2 mb-1">
        <Link href="/crypto/meme-coins" className="text-muted-foreground hover:text-foreground transition-colors">
          <ArrowLeft className="h-4 w-4" />
        </Link>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <BarChart3 className="h-6 w-6 text-violet-400" />
          Meme Analytics
        </h1>
      </div>

      {/* Overview Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Total Liquidity</p>
          <p className="text-xl font-bold font-mono tabular-nums">{formatUSD(totalLiquidity)}</p>
          <p className="text-xs text-emerald-500 font-medium mt-1">+12.4% (24h)</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">24h Volume</p>
          <p className="text-xl font-bold font-mono tabular-nums">{formatUSD(totalVolume)}</p>
          <p className="text-xs text-emerald-500 font-medium mt-1">+18.7% vs avg</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Active Pools</p>
          <p className="text-xl font-bold font-mono tabular-nums">{TOP_POOLS.length}</p>
          <p className="text-xs text-emerald-500 font-medium mt-1">+3 new today</p>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <p className="text-xs text-muted-foreground mb-1">Avg APR</p>
          <p className="text-xl font-bold font-mono tabular-nums">18.6%</p>
          <p className="text-xs text-amber-500 font-medium mt-1">High risk pool</p>
        </div>
      </div>

      {/* Volume Heatmap */}
      <div className="bg-card border border-border rounded-xl p-5">
        <h2 className="font-semibold flex items-center gap-2 mb-4">
          <Activity className="h-4 w-4 text-violet-400" />
          24h Volume Heatmap
        </h2>
        <div className="overflow-x-auto">
          <div className="min-w-[600px]">
            <div className="grid grid-cols-[60px_repeat(12,1fr)] gap-1 mb-1">
              <div />
              {VOLUME_DATA.map((d) => (
                <div key={d.hour} className="text-[10px] text-muted-foreground text-center">{d.hour}</div>
              ))}
            </div>
            {[
              { label: "SOL", key: "sol" as const, color: "bg-violet-500" },
              { label: "ETH", key: "eth" as const, color: "bg-blue-500" },
              { label: "BSC", key: "bsc" as const, color: "bg-yellow-500" },
              { label: "BASE", key: "base" as const, color: "bg-sky-500" },
            ].map((chain) => {
              const maxVal = Math.max(...VOLUME_DATA.map((d) => d[chain.key]));
              return (
                <div key={chain.label} className="grid grid-cols-[60px_repeat(12,1fr)] gap-1 mb-1.5 items-center">
                  <span className="text-xs font-medium text-muted-foreground">{chain.label}</span>
                  {VOLUME_DATA.map((d) => {
                    const intensity = (d[chain.key] / maxVal) * 100;
                    return (
                      <div key={d.hour} className="h-6 rounded relative overflow-hidden">
                        <div
                          className={cn("absolute inset-0 rounded opacity-30", chain.color)}
                          style={{ opacity: 0.1 + (intensity / 100) * 0.7 }}
                        />
                        <div
                          className={cn("absolute bottom-0 left-0 right-0 rounded", chain.color)}
                          style={{ height: `${intensity}%`, opacity: 0.6 + (intensity / 100) * 0.4 }}
                        />
                        <span className="absolute inset-0 flex items-center justify-center text-[9px] font-mono text-white mix-blend-overlay">
                          {d[chain.key].toFixed(1)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Liquidity Overview */}
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        <div className="p-4 border-b border-border flex items-center justify-between">
          <h2 className="font-semibold flex items-center gap-2">
            <DollarSign className="h-4 w-4 text-emerald-400" />
            Top Liquidity Pools
          </h2>
          <span className="text-xs text-muted-foreground">By liquidity</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-xs text-muted-foreground">
                <th className="text-left px-4 py-2.5 font-medium">Pool</th>
                <th className="text-left px-4 py-2.5 font-medium">Chain</th>
                <th className="text-right px-4 py-2.5 font-medium">Liquidity</th>
                <th className="text-right px-4 py-2.5 font-medium">24h Volume</th>
                <th className="text-right px-4 py-2.5 font-medium">Change</th>
                <th className="text-right px-4 py-2.5 font-medium">APR</th>
              </tr>
            </thead>
            <tbody>
              {TOP_POOLS.map((pool) => (
                <tr key={pool.token} className="border-b border-border/50 hover:bg-muted/30 transition-colors">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="w-7 h-7 rounded-full bg-gradient-to-br from-emerald-500/20 to-emerald-500/5 flex items-center justify-center text-xs font-bold text-emerald-400">
                        {pool.token.charAt(0)}
                      </div>
                      <div>
                        <div className="font-semibold">{pool.token}</div>
                        <div className="text-[10px] text-muted-foreground">{pool.name}</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <ChainBadge chain={pool.chain} />
                  </td>
                  <td className="px-4 py-3 text-right font-mono font-medium tabular-nums text-xs">{pool.liquidity}</td>
                  <td className="px-4 py-3 text-right font-mono font-medium tabular-nums text-xs">{pool.volume24h}</td>
                  <td className={cn("px-4 py-3 text-right font-mono text-xs font-bold tabular-nums", pool.change24h >= 0 ? "text-emerald-500" : "text-red-500")}>
                    {pool.change24h >= 0 ? "+" : ""}{pool.change24h.toFixed(1)}%
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-xs font-bold text-emerald-500 tabular-nums">{pool.apr.toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Wallet Tracking + Social */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Wallet Tracking */}
        <div className="bg-card border border-border rounded-xl overflow-hidden">
          <div className="p-4 border-b border-border flex items-center justify-between">
            <h2 className="font-semibold flex items-center gap-2">
              <Users className="h-4 w-4 text-cyan-400" />
              Top Traders
            </h2>
            <span className="text-xs text-muted-foreground">24h activity</span>
          </div>
          <div className="divide-y divide-border/50">
            {WALLETS.map((w) => (
              <div key={w.address} className="px-4 py-3 hover:bg-muted/20 transition-colors">
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center gap-2">
                    <div className="w-7 h-7 rounded-full bg-gradient-to-br from-cyan-500/20 to-cyan-500/5 flex items-center justify-center text-[10px] font-bold text-cyan-400">
                      {w.label.charAt(0)}
                    </div>
                    <div>
                      <p className="text-sm font-semibold">{w.label}</p>
                      <code className="text-[10px] text-muted-foreground font-mono">{w.address}</code>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className={cn("text-sm font-bold font-mono tabular-nums", w.profit >= 0 ? "text-emerald-500" : "text-red-500")}>
                      +{formatUSD(w.profit)}
                    </p>
                    <p className="text-xs text-emerald-500 font-mono">+{w.profitPercent.toFixed(1)}%</p>
                  </div>
                </div>
                <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                  <span>{w.trades24h} trades | Most: {w.mostTraded}</span>
                  <span>Invested: {w.totalInvested}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Trending with Social */}
        <div className="bg-card border border-border rounded-xl overflow-hidden">
          <div className="p-4 border-b border-border flex items-center justify-between">
            <h2 className="font-semibold flex items-center gap-2">
              <Flame className="h-4 w-4 text-orange-400" />
              Trending by Social
            </h2>
            <span className="text-xs text-muted-foreground">24h mentions</span>
          </div>
          <div className="divide-y divide-border/50">
            {SOCIAL_TOKENS.map((t) => (
              <div key={t.symbol} className="px-4 py-3 hover:bg-muted/20 transition-colors">
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <div className="w-7 h-7 rounded-full bg-gradient-to-br from-orange-500/20 to-orange-500/5 flex items-center justify-center text-xs font-bold text-orange-400">
                      {t.symbol.charAt(0)}
                    </div>
                    <div>
                      <div className="flex items-center gap-1.5">
                        <span className="font-semibold text-sm">{t.symbol}</span>
                        <ChainBadge chain={t.chain} />
                      </div>
                      <p className="text-[10px] text-muted-foreground">{t.name}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className={cn("text-sm font-bold font-mono tabular-nums", t.change1h >= 0 ? "text-emerald-500" : "text-red-500")}>
                      {t.change1h >= 0 ? "+" : ""}{t.change1h.toFixed(1)}%
                    </p>
                    <p className="text-xs text-muted-foreground">1h</p>
                  </div>
                </div>
                <div className="grid grid-cols-3 gap-2 text-[10px]">
                  <div className="flex items-center gap-1 text-muted-foreground">
                    <Globe className="h-3 w-3" />
                    {t.mentions24h.toLocaleString()} mentions
                  </div>
                  <div className="flex items-center gap-1 text-muted-foreground">
                    <Users className="h-3 w-3" />
                    {(t.twitterFollowers / 1000).toFixed(0)}K / {(t.telegramMembers / 1000).toFixed(0)}K
                  </div>
                  <div className="text-right">
                    <SentimentBadge sentiment={t.sentiment} />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function ChainBadge({ chain }: { chain: string }) {
  const colors: Record<string, string> = {
    SOL: "bg-violet-500/10 text-violet-400 border-violet-500/20",
    ETH: "bg-blue-500/10 text-blue-400 border-blue-500/20",
    BSC: "bg-yellow-500/10 text-yellow-400 border-yellow-500/20",
    BASE: "bg-sky-500/10 text-sky-400 border-sky-500/20",
  };
  return (
    <span className={cn("text-[10px] px-1.5 py-0.5 rounded font-medium border", colors[chain] || colors.ETH)}>
      {chain}
    </span>
  );
}

function SentimentBadge({ sentiment }: { sentiment: "bullish" | "bearish" | "neutral" }) {
  const styles = {
    bullish: "text-emerald-500 bg-emerald-500/10",
    bearish: "text-red-500 bg-red-500/10",
    neutral: "text-amber-500 bg-amber-500/10",
  };
  return (
    <span className={cn("text-[10px] px-1.5 py-0.5 rounded font-medium", styles[sentiment])}>
      {sentiment === "bullish" ? "🐂" : sentiment === "bearish" ? "🐻" : "➖"} {sentiment.toUpperCase()}
    </span>
  );
}
