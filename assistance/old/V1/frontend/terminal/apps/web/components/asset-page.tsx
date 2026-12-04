"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { Star, TrendingUp, TrendingDown, Search, BarChart3, Activity } from "lucide-react";

const MOCK_ASSETS: Record<string, { symbol: string; name: string; price: number; change: number; volume: string; marketCap?: string }[]> = {
  crypto: [
    { symbol: "BTCUSD", name: "Bitcoin", price: 68420.50, change: 2.34, volume: "32.4B", marketCap: "1.35T" },
    { symbol: "ETHUSD", name: "Ethereum", price: 3520.75, change: 1.87, volume: "18.2B", marketCap: "423B" },
    { symbol: "SOLUSD", name: "Solana", price: 178.25, change: 5.42, volume: "4.8B", marketCap: "78B" },
    { symbol: "XRPUSD", name: "Ripple", price: 0.6245, change: -1.23, volume: "2.1B", marketCap: "34B" },
    { symbol: "ADAUSD", name: "Cardano", price: 0.4521, change: 3.12, volume: "1.2B", marketCap: "16B" },
    { symbol: "DOTUSD", name: "Polkadot", price: 7.82, change: -0.85, volume: "890M", marketCap: "11B" },
    { symbol: "LINKUSD", name: "Chainlink", price: 17.75, change: 4.56, volume: "1.5B", marketCap: "10B" },
    { symbol: "AVAXUSD", name: "Avalanche", price: 38.42, change: -2.18, volume: "980M", marketCap: "14B" },
  ],
  forex: [
    { symbol: "EURUSD", name: "Euro / US Dollar", price: 1.0845, change: 0.12, volume: "89.2B" },
    { symbol: "GBPUSD", name: "Pound / US Dollar", price: 1.2732, change: -0.08, volume: "45.6B" },
    { symbol: "USDJPY", name: "US Dollar / Yen", price: 156.42, change: 0.45, volume: "67.3B" },
    { symbol: "AUDUSD", name: "Australian Dollar / US Dollar", price: 0.6581, change: -0.23, volume: "22.1B" },
    { symbol: "USDCAD", name: "US Dollar / Canadian Dollar", price: 1.3625, change: 0.15, volume: "18.9B" },
    { symbol: "NZDUSD", name: "New Zealand Dollar / US Dollar", price: 0.5942, change: -0.31, volume: "8.4B" },
  ],
  stocks: [
    { symbol: "AAPL", name: "Apple Inc.", price: 189.52, change: 1.23, volume: "8.9B" },
    { symbol: "NVDA", name: "NVIDIA Corporation", price: 924.15, change: 3.67, volume: "42.1B" },
    { symbol: "TSLA", name: "Tesla Inc.", price: 175.35, change: -2.14, volume: "15.3B" },
    { symbol: "MSFT", name: "Microsoft Corporation", price: 425.30, change: 0.87, volume: "12.5B" },
    { symbol: "AMZN", name: "Amazon.com Inc.", price: 182.15, change: 1.54, volume: "10.2B" },
    { symbol: "GOOGL", name: "Alphabet Inc.", price: 168.90, change: -0.42, volume: "7.8B" },
  ],
  indices: [
    { symbol: "SPX", name: "S&P 500", price: 5342.10, change: 0.54, volume: "124B" },
    { symbol: "NSX", name: "Nasdaq 100", price: 18720.50, change: 0.82, volume: "89B" },
    { symbol: "DJI", name: "Dow Jones Industrial", price: 39240.30, change: 0.31, volume: "45B" },
    { symbol: "FTSE", name: "FTSE 100", price: 8240.60, change: -0.18, volume: "12B" },
    { symbol: "DAX", name: "DAX 40", price: 18450.20, change: 0.45, volume: "18B" },
    { symbol: "NKY", name: "Nikkei 225", price: 38210.80, change: -0.62, volume: "22B" },
  ],
  commodities: [
    { symbol: "XAUUSD", name: "Gold", price: 2345.80, change: -0.23, volume: "12.1B" },
    { symbol: "XAGUSD", name: "Silver", price: 28.45, change: 1.34, volume: "3.2B" },
    { symbol: "USOIL", name: "Crude Oil (WTI)", price: 78.42, change: -1.12, volume: "8.9B" },
    { symbol: "UKOIL", name: "Brent Crude Oil", price: 82.35, change: -0.89, volume: "6.7B" },
    { symbol: "XPTUSD", name: "Platinum", price: 945.20, change: 0.56, volume: "890M" },
  ],
  futures: [
    { symbol: "ES", name: "S&P 500 E-Mini", price: 5345.50, change: 0.48, volume: "2.1M" },
    { symbol: "NQ", name: "Nasdaq 100 E-Mini", price: 18730.00, change: 0.75, volume: "1.8M" },
    { symbol: "YM", name: "Dow Jones E-Mini", price: 39250.00, change: 0.28, volume: "890K" },
    { symbol: "CL", name: "Crude Oil Futures", price: 78.50, change: -1.08, volume: "1.5M" },
    { symbol: "GC", name: "Gold Futures", price: 2348.20, change: -0.18, volume: "980K" },
  ],
};

const ICONS: Record<string, React.ElementType> = {
  crypto: TrendingUp,
  forex: TrendingDown,
  stocks: BarChart3,
  indices: Activity,
  commodities: TrendingUp,
  futures: Activity,
};

export function createAssetPage(assetClass: string, title: string, color: string) {
  const PageComponent = () => {
    const [search, setSearch] = React.useState("");
    const assets = MOCK_ASSETS[assetClass] || [];
    const Icon = ICONS[assetClass] || Star;
    const filtered = assets.filter(a => a.symbol.toLowerCase().includes(search.toLowerCase()) || a.name.toLowerCase().includes(search.toLowerCase()));

    return (
      <div className="flex flex-col h-full bg-background overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
          <div className="flex items-center gap-3">
            <div className="flex items-center justify-center w-9 h-9 rounded-lg" style={{ backgroundColor: color + "20" }}>
              <Icon className="h-5 w-5" style={{ color }} />
            </div>
            <div>
              <h1 className="text-lg font-semibold">{title} Market</h1>
              <p className="text-xs text-muted-foreground">Real-time prices and market data</p>
            </div>
          </div>
          <div className="relative w-64">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
            <input type="text" placeholder={`Search ${assetClass}...`} value={search} onChange={e => setSearch(e.target.value)}
              className="w-full pl-9 pr-4 py-2 bg-muted/50 border border-border rounded-lg text-xs placeholder:text-muted-foreground focus:outline-none focus:border-primary/50" />
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-4">
          <div className="bg-card border border-border rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-[10px] text-muted-foreground uppercase tracking-wider bg-muted/20">
                  <th className="text-left px-4 py-3 font-medium">Symbol</th>
                  <th className="text-left px-4 py-3 font-medium">Name</th>
                  <th className="text-right px-4 py-3 font-medium">Price</th>
                  <th className="text-right px-4 py-3 font-medium">24h Change</th>
                  <th className="text-right px-4 py-3 font-medium">Volume</th>
                  {assets[0]?.marketCap && <th className="text-right px-4 py-3 font-medium">Market Cap</th>}
                  <th className="text-right px-4 py-3 font-medium">Watch</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map(asset => (
                  <tr key={asset.symbol} className="border-b border-border/50 hover:bg-muted/20 transition-colors cursor-pointer">
                    <td className="px-4 py-3 text-xs font-semibold">{asset.symbol}</td>
                    <td className="px-4 py-3 text-xs text-muted-foreground">{asset.name}</td>
                    <td className="px-4 py-3 text-right text-xs font-mono tabular-nums">
                      ${asset.price.toLocaleString(undefined, { minimumFractionDigits: asset.price < 100 ? 4 : 2 })}
                    </td>
                    <td className={cn("px-4 py-3 text-right text-xs font-mono font-medium tabular-nums", asset.change >= 0 ? "text-emerald-500" : "text-red-500")}>
                      {asset.change >= 0 ? "+" : ""}{asset.change}%
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-mono tabular-nums text-muted-foreground">${asset.volume}</td>
                    {assets[0]?.marketCap && <td className="px-4 py-3 text-right text-xs font-mono tabular-nums text-muted-foreground">${(asset as any).marketCap}</td>}
                    <td className="px-4 py-3 text-right">
                      <button className="text-muted-foreground hover:text-amber-400 transition-colors">
                        <Star className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  };
  return PageComponent;
}
