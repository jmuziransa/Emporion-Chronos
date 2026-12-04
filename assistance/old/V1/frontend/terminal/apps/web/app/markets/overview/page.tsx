import { Globe, TrendingUp, TrendingDown, Maximize2 } from "lucide-react";

export default function MarketOverviewPage() {
  return (
    <div className="flex flex-col h-full p-6 space-y-6 overflow-y-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Globe className="h-6 w-6 text-primary" />
            Global Markets Overview
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Macro trends across major indices and digital assets.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-card border border-border rounded-xl p-6 shadow-sm">
            <h2 className="font-semibold mb-4">Market Heatmap</h2>
            <div className="grid grid-cols-4 gap-2 aspect-[2/1]">
              <div className="col-span-2 row-span-2 bg-emerald-500/20 border border-emerald-500/50 rounded flex flex-col items-center justify-center p-2 group hover:bg-emerald-500/30 transition-colors cursor-pointer">
                <span className="font-bold">BTC</span>
                <span className="text-emerald-500 text-sm">+2.4%</span>
              </div>
              <div className="col-span-1 row-span-1 bg-red-500/20 border border-red-500/50 rounded flex flex-col items-center justify-center p-2 hover:bg-red-500/30 transition-colors cursor-pointer">
                <span className="font-bold text-sm">ETH</span>
                <span className="text-red-500 text-xs">-1.1%</span>
              </div>
              <div className="col-span-1 row-span-2 bg-emerald-500/40 border border-emerald-500/50 rounded flex flex-col items-center justify-center p-2 hover:bg-emerald-500/50 transition-colors cursor-pointer">
                <span className="font-bold">SOL</span>
                <span className="text-emerald-400 text-sm">+8.4%</span>
              </div>
              <div className="col-span-1 row-span-1 bg-muted/50 border border-border rounded flex flex-col items-center justify-center p-2 hover:bg-muted transition-colors cursor-pointer">
                <span className="font-bold text-sm">XRP</span>
                <span className="text-muted-foreground text-xs">0.0%</span>
              </div>
            </div>
          </div>
        </div>

        <div className="space-y-6">
          <div className="bg-card border border-border rounded-xl p-6 shadow-sm">
            <h2 className="font-semibold mb-4 text-sm uppercase tracking-wider text-muted-foreground">Top Gainers</h2>
            <div className="space-y-3">
              {['PEPE', 'WIF', 'BONK', 'DOGE'].map((coin, i) => (
                <div key={coin} className="flex justify-between items-center text-sm">
                  <span className="font-medium">{coin}/USDT</span>
                  <span className="text-emerald-500 flex items-center">
                    <TrendingUp className="h-3 w-3 mr-1" />
                    +{(Math.random() * 20 + 5).toFixed(1)}%
                  </span>
                </div>
              ))}
            </div>
          </div>
          <div className="bg-card border border-border rounded-xl p-6 shadow-sm">
            <h2 className="font-semibold mb-4 text-sm uppercase tracking-wider text-muted-foreground">Top Losers</h2>
            <div className="space-y-3">
              {['LINK', 'UNI', 'ADA', 'DOT'].map((coin, i) => (
                <div key={coin} className="flex justify-between items-center text-sm">
                  <span className="font-medium">{coin}/USDT</span>
                  <span className="text-red-500 flex items-center">
                    <TrendingDown className="h-3 w-3 mr-1" />
                    -{(Math.random() * 10 + 2).toFixed(1)}%
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
