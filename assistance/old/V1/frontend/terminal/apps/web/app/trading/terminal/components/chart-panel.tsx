"use client";
import { TrendingUp, BarChart3, Layers } from "lucide-react";
import { cn } from "@/lib/utils";
import { TradingChart } from "@/components/trading-chart";

interface ChartPanelProps {
  chartData: { time: string; open: number; high: number; low: number; close: number }[];
}

export function ChartPanel({ chartData }: ChartPanelProps) {
  return (
    <div className="flex flex-col h-full bg-card">
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-border bg-card/50 shrink-0">
        <div className="flex items-center gap-1">
          {["1m", "5m", "15m", "1H", "4H", "1D", "1W"].map((tf) => (
            <button
              key={tf}
              className={cn(
                "px-2 py-0.5 text-[10px] font-medium rounded transition-colors",
                tf === "1H" ? "bg-primary/20 text-primary" : "text-muted-foreground hover:bg-muted"
              )}
            >
              {tf}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <button className="p-1 rounded hover:bg-muted transition-colors"><BarChart3 className="h-3.5 w-3.5" /></button>
          <button className="p-1 rounded hover:bg-muted transition-colors"><TrendingUp className="h-3.5 w-3.5" /></button>
          <button className="p-1 rounded hover:bg-muted transition-colors"><Layers className="h-3.5 w-3.5" /></button>
        </div>
      </div>
      <div className="flex-1 relative min-h-0">
        <TradingChart data={chartData} />
      </div>
    </div>
  );
}
