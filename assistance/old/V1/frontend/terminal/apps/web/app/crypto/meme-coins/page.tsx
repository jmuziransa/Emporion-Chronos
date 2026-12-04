"use client";

import { useState } from "react";
import {
  Ghost,
  AlertTriangle,
  TrendingUp,
  TrendingDown,
  Activity,
  Zap,
  Radar,
  BarChart3,
  Bot,
  Crosshair,
  ExternalLink,
  Clock,
  DollarSign,
  Users,
  Flame,
  ArrowRight,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";

const trendingCoins = [
  {
    symbol: "DOGE",
    name: "Dogecoin",
    price: 0.1847,
    change24h: 12.4,
    volume: "1.24B",
    marketCap: "24.8B",
    sparkline: [30, 45, 38, 52, 48, 65, 72, 68, 75, 82, 78, 88],
    color: "from-yellow-500/20 to-yellow-500/5",
  },
  {
    symbol: "SHIB",
    name: "Shiba Inu",
    price: 0.00002847,
    change24h: 8.1,
    volume: "452M",
    marketCap: "16.8B",
    sparkline: [20, 28, 32, 30, 38, 42, 45, 48, 44, 52, 50, 55],
    color: "from-orange-500/20 to-orange-500/5",
  },
  {
    symbol: "PEPE",
    name: "Pepe",
    price: 0.00001523,
    change24h: -5.2,
    volume: "218M",
    marketCap: "6.4B",
    sparkline: [60, 55, 52, 48, 50, 45, 42, 38, 40, 35, 38, 32],
    color: "from-green-500/20 to-green-500/5",
  },
  {
    symbol: "WIF",
    name: "dogwifhat",
    price: 2.34,
    change24h: 24.8,
    volume: "892M",
    marketCap: "2.3B",
    sparkline: [15, 22, 28, 35, 42, 55, 60, 58, 68, 75, 82, 90],
    color: "from-pink-500/20 to-pink-500/5",
  },
  {
    symbol: "BONK",
    name: "Bonk",
    price: 0.00003241,
    change24h: 15.7,
    volume: "345M",
    marketCap: "2.1B",
    sparkline: [25, 30, 28, 35, 42, 48, 52, 55, 60, 58, 65, 70],
    color: "from-amber-500/20 to-amber-500/5",
  },
  {
    symbol: "FLOKI",
    name: "Floki Inu",
    price: 0.0002187,
    change24h: -2.3,
    volume: "198M",
    marketCap: "2.0B",
    sparkline: [50, 48, 52, 45, 42, 40, 38, 42, 40, 38, 35, 37],
    color: "from-violet-500/20 to-violet-500/5",
  },
  {
    symbol: "BRETT",
    name: "Brett",
    price: 0.1456,
    change24h: 31.2,
    volume: "167M",
    marketCap: "1.4B",
    sparkline: [10, 18, 25, 32, 40, 52, 60, 72, 68, 78, 85, 92],
    color: "from-blue-500/20 to-blue-500/5",
  },
  {
    symbol: "MOG",
    name: "Mog Coin",
    price: 0.000002847,
    change24h: 42.1,
    volume: "124M",
    marketCap: "890M",
    sparkline: [8, 12, 18, 25, 30, 45, 55, 68, 72, 80, 88, 95],
    color: "from-emerald-500/20 to-emerald-500/5",
  },
];

const newListings = [
  {
    symbol: "ZIGGY",
    name: "ZiggyTheCat",
    chain: "SOL",
    age: "12m ago",
    liquidity: "$245K",
    change: 1842.5,
    holders: 342,
  },
  {
    symbol: "NEKO",
    name: "NekoSwap",
    chain: "ETH",
    age: "30m ago",
    liquidity: "$89K",
    change: 623.1,
    holders: 128,
  },
  {
    symbol: "GRUMPS",
    name: "GrumpyDog",
    chain: "BASE",
    age: "2h ago",
    liquidity: "$1.2M",
    change: 312.4,
    holders: 1842,
  },
  {
    symbol: "SAMBO",
    name: "SamboInu",
    chain: "BSC",
    age: "4h ago",
    liquidity: "$456K",
    change: -24.5,
    holders: 567,
  },
  {
    symbol: "RIBBIT",
    name: "RibbitCoin",
    chain: "SOL",
    age: "6h ago",
    liquidity: "$2.1M",
    change: 187.3,
    holders: 3421,
  },
];

const subSections = [
  {
    title: "Scanner",
    description: "Live token scanner with honeypot detection, whale alerts, and contract verification.",
    icon: Crosshair,
    href: "/crypto/meme-coins/scanner",
    accent: "text-cyan-400",
    bg: "bg-cyan-400/10 group-hover:bg-cyan-400/20",
    border: "border-cyan-400/20 group-hover:border-cyan-400/40",
  },
  {
    title: "Trading",
    description: "Execute meme coin trades with slippage control, gas optimization, and quick-buy presets.",
    icon: Zap,
    href: "/crypto/meme-coins/trading",
    accent: "text-emerald-400",
    bg: "bg-emerald-400/10 group-hover:bg-emerald-400/20",
    border: "border-emerald-400/20 group-hover:border-emerald-400/40",
  },
  {
    title: "Analytics",
    description: "Liquidity flows, volume heatmaps, wallet tracking, and portfolio analysis.",
    icon: BarChart3,
    href: "/crypto/meme-coins/analytics",
    accent: "text-violet-400",
    bg: "bg-violet-400/10 group-hover:bg-violet-400/20",
    border: "border-violet-400/20 group-hover:border-violet-400/40",
  },
  {
    title: "Automation",
    description: "Set up snipers, DCA bots, momentum strategies, and copy trading automations.",
    icon: Bot,
    href: "/crypto/meme-coins/automation",
    accent: "text-amber-400",
    bg: "bg-amber-400/10 group-hover:bg-amber-400/20",
    border: "border-amber-400/20 group-hover:border-amber-400/40",
  },
];

function MiniSparkline({ data, positive }: { data: number[]; positive: boolean }) {
  const max = Math.max(...data);
  const min = Math.min(...data);
  const range = max - min || 1;
  return (
    <div className="flex items-end gap-[2px] h-8">
      {data.map((val, i) => {
        const height = ((val - min) / range) * 100;
        return (
          <div
            key={i}
            className={cn(
              "w-[3px] rounded-full transition-all",
              positive ? "bg-emerald-500/70" : "bg-red-500/70",
              i === data.length - 1 && (positive ? "bg-emerald-400" : "bg-red-400")
            )}
            style={{ height: `${Math.max(height, 8)}%` }}
          />
        );
      })}
    </div>
  );
}

function FearGreedGauge({ value }: { value: number }) {
  const rotation = (value / 100) * 180 - 90;
  const label =
    value <= 20 ? "Extreme Fear" :
    value <= 40 ? "Fear" :
    value <= 60 ? "Neutral" :
    value <= 80 ? "Greed" :
    "Extreme Greed";
  const color =
    value <= 20 ? "text-red-500" :
    value <= 40 ? "text-orange-400" :
    value <= 60 ? "text-yellow-400" :
    value <= 80 ? "text-emerald-400" :
    "text-emerald-500";

  return (
    <div className="flex flex-col items-center gap-1">
      <div className="relative w-28 h-14 overflow-hidden">
        {/* Background arc */}
        <div className="absolute inset-0 rounded-t-full border-[6px] border-b-0 border-muted" />
        {/* Colored arc segments */}
        <div
          className="absolute inset-0 rounded-t-full border-[6px] border-b-0"
          style={{
            borderColor: "transparent",
            background: `conic-gradient(from 180deg at 50% 100%, #ef4444 0deg, #f97316 45deg, #eab308 90deg, #22c55e 135deg, #10b981 180deg, transparent 180deg)`,
            WebkitMask: "radial-gradient(farthest-side at 50% 100%, transparent calc(100% - 6px), black calc(100% - 6px))",
            mask: "radial-gradient(farthest-side at 50% 100%, transparent calc(100% - 6px), black calc(100% - 6px))",
          }}
        />
        {/* Needle */}
        <div
          className="absolute bottom-0 left-1/2 origin-bottom h-12 w-[2px] bg-foreground rounded-full"
          style={{ transform: `translateX(-50%) rotate(${rotation}deg)` }}
        />
        <div className="absolute bottom-0 left-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-foreground" />
      </div>
      <span className={cn("text-sm font-bold tabular-nums", color)}>{value}</span>
      <span className={cn("text-xs font-medium", color)}>{label}</span>
    </div>
  );
}

export default function MemeCoinsPage() {
  const [hoveredCoin, setHoveredCoin] = useState<string | null>(null);

  return (
    <div className="flex flex-col h-full p-6 space-y-6 overflow-y-auto">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Ghost className="h-6 w-6 text-primary" />
            Meme Coin Radar
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            High risk, high reward. Track the most volatile assets in real-time.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-2 text-xs font-medium text-emerald-500 bg-emerald-500/10 px-3 py-1.5 rounded-full border border-emerald-500/20">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            Live Feed Connected
          </span>
        </div>
      </div>

      {/* Risk Warning Banner */}
      <div className="bg-destructive/10 border border-destructive/20 text-destructive-foreground p-4 rounded-lg flex items-start gap-3">
        <ShieldAlert className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
        <div className="text-sm">
          <span className="font-bold text-destructive">⚠ HIGH RISK WARNING:</span>{" "}
          Meme coins are extremely volatile, often illiquid, and susceptible to rug pulls.
          Only trade with funds you can afford to lose entirely. Our algorithms highlight trending tokens
          but <span className="font-semibold">do not constitute financial advice</span>. DYOR.
        </div>
      </div>

      {/* Quick Stats Row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-card border border-border rounded-lg p-4">
          <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <DollarSign className="h-3.5 w-3.5" />
            Total Meme Market Cap
          </div>
          <div className="text-xl font-bold font-mono tabular-nums">$58.4B</div>
          <div className="text-xs text-emerald-500 font-medium tabular-nums mt-1">+4.2% (24h)</div>
        </div>
        <div className="bg-card border border-border rounded-lg p-4">
          <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <Activity className="h-3.5 w-3.5" />
            24h Volume
          </div>
          <div className="text-xl font-bold font-mono tabular-nums">$4.82B</div>
          <div className="text-xs text-emerald-500 font-medium tabular-nums mt-1">+18.7% vs avg</div>
        </div>
        <div className="bg-card border border-border rounded-lg p-4">
          <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <Users className="h-3.5 w-3.5" />
            Active Traders
          </div>
          <div className="text-xl font-bold font-mono tabular-nums">842K</div>
          <div className="text-xs text-emerald-500 font-medium tabular-nums mt-1">+12.3% (24h)</div>
        </div>
        <div className="bg-card border border-border rounded-lg p-4 flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
              <Flame className="h-3.5 w-3.5" />
              Fear & Greed
            </div>
          </div>
          <FearGreedGauge value={72} />
        </div>
      </div>

      {/* Trending Coins Grid */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-primary" />
            Top Trending Meme Coins
          </h2>
          <span className="text-xs text-muted-foreground">Updated 12s ago</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {trendingCoins.map((coin) => {
            const isPositive = coin.change24h >= 0;
            return (
              <div
                key={coin.symbol}
                className={cn(
                  "bg-card border border-border rounded-xl p-4 cursor-pointer transition-all duration-200 group",
                  "hover:border-primary/40 hover:shadow-lg hover:shadow-primary/5",
                  hoveredCoin === coin.symbol && "border-primary/40"
                )}
                onMouseEnter={() => setHoveredCoin(coin.symbol)}
                onMouseLeave={() => setHoveredCoin(null)}
              >
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <div className={cn("w-8 h-8 rounded-full bg-gradient-to-br flex items-center justify-center text-xs font-bold", coin.color)}>
                      {coin.symbol.charAt(0)}
                    </div>
                    <div>
                      <div className="font-bold text-sm">{coin.symbol}</div>
                      <div className="text-[10px] text-muted-foreground">{coin.name}</div>
                    </div>
                  </div>
                  <div className={cn("flex items-center gap-1 text-xs font-bold tabular-nums", isPositive ? "text-emerald-500" : "text-red-500")}>
                    {isPositive ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
                    {isPositive ? "+" : ""}
                    {coin.change24h}%
                  </div>
                </div>
                <div className="font-mono text-lg font-bold tabular-nums mb-2">
                  ${coin.price < 0.001 ? coin.price.toFixed(8) : coin.price < 1 ? coin.price.toFixed(4) : coin.price.toFixed(2)}
                </div>
                <div className="flex items-end justify-between">
                  <MiniSparkline data={coin.sparkline} positive={isPositive} />
                  <div className="text-right">
                    <div className="text-[10px] text-muted-foreground">Vol</div>
                    <div className="text-xs font-mono font-medium tabular-nums">${coin.volume}</div>
                    <div className="text-[10px] text-muted-foreground mt-0.5">MCap</div>
                    <div className="text-xs font-mono font-medium tabular-nums">${coin.marketCap}</div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* New Listings */}
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        <div className="p-4 border-b border-border flex items-center justify-between">
          <h2 className="font-semibold flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-amber-400" />
            New Listings
          </h2>
          <span className="text-xs text-muted-foreground">Recently launched tokens</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-xs text-muted-foreground">
                <th className="text-left px-4 py-2.5 font-medium">Token</th>
                <th className="text-left px-4 py-2.5 font-medium">Chain</th>
                <th className="text-right px-4 py-2.5 font-medium">Age</th>
                <th className="text-right px-4 py-2.5 font-medium">Liquidity</th>
                <th className="text-right px-4 py-2.5 font-medium">Change</th>
                <th className="text-right px-4 py-2.5 font-medium">Holders</th>
                <th className="text-right px-4 py-2.5 font-medium">Action</th>
              </tr>
            </thead>
            <tbody>
              {newListings.map((token) => {
                const isPositive = token.change >= 0;
                return (
                  <tr
                    key={token.symbol}
                    className="border-b border-border/50 hover:bg-muted/30 transition-colors"
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="w-6 h-6 rounded-full bg-primary/10 flex items-center justify-center text-[10px] font-bold text-primary">
                          {token.symbol.charAt(0)}
                        </div>
                        <div>
                          <div className="font-semibold">{token.symbol}</div>
                          <div className="text-[10px] text-muted-foreground">{token.name}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-left">
                      <span className={cn(
                        "text-xs px-1.5 py-0.5 rounded font-medium",
                        token.chain === "SOL" ? "bg-violet-500/10 text-violet-400" :
                        token.chain === "ETH" ? "bg-blue-500/10 text-blue-400" :
                        token.chain === "BASE" ? "bg-sky-500/10 text-sky-400" :
                        "bg-yellow-500/10 text-yellow-400"
                      )}>
                        {token.chain}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span className="flex items-center gap-1 justify-end text-xs text-muted-foreground">
                        <Clock className="h-3 w-3" />
                        {token.age}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-mono font-medium tabular-nums text-xs">
                      {token.liquidity}
                    </td>
                    <td className={cn("px-4 py-3 text-right font-mono font-bold tabular-nums text-xs", isPositive ? "text-emerald-500" : "text-red-500")}>
                      {isPositive ? "+" : ""}{token.change.toFixed(1)}%
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums text-xs text-muted-foreground">
                      {token.holders.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button className="text-xs px-2.5 py-1 rounded bg-primary/10 text-primary hover:bg-primary/20 transition-colors font-medium">
                        View
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Sub-Section Navigation */}
      <div>
        <h2 className="text-lg font-semibold mb-3 flex items-center gap-2">
          <Radar className="h-5 w-5 text-primary" />
          Meme Coin Tools
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {subSections.map((section) => (
            <a
              key={section.title}
              href={section.href}
              className={cn(
                "group bg-card border rounded-xl p-5 transition-all duration-200 cursor-pointer hover:shadow-lg",
                section.border
              )}
            >
              <div className={cn("w-10 h-10 rounded-lg flex items-center justify-center mb-3 transition-colors", section.bg)}>
                <section.icon className={cn("h-5 w-5", section.accent)} />
              </div>
              <h3 className="font-semibold mb-1 flex items-center gap-2">
                {section.title}
                <ArrowRight className="h-3.5 w-3.5 text-muted-foreground opacity-0 group-hover:opacity-100 group-hover:translate-x-1 transition-all" />
              </h3>
              <p className="text-xs text-muted-foreground leading-relaxed">
                {section.description}
              </p>
            </a>
          ))}
        </div>
      </div>
    </div>
  );
}
