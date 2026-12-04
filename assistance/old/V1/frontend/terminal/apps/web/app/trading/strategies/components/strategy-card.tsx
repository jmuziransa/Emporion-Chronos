"use client";

import { cn } from "@/lib/utils";
import { Check, Play } from "lucide-react";
import { Strategy } from "../types";

const typeColors = {
  indicator: "bg-blue-500/10 text-blue-400",
  ict: "bg-purple-500/10 text-purple-400",
  ml: "bg-emerald-500/10 text-emerald-400",
  hybrid: "bg-amber-500/10 text-amber-400",
};

export function StrategyCard({ strategy, isSelected, onClick, onActivate }: {
  strategy: Strategy;
  isSelected: boolean;
  onClick: () => void;
  onActivate: (id: string, active: boolean) => void;
}) {
  return (
    <div
      onClick={onClick}
      className={cn(
        "p-3 rounded-lg border cursor-pointer transition-all group",
        isSelected
          ? "bg-primary/5 border-primary/50 shadow-sm"
          : "bg-card border-border hover:border-primary/30 hover:bg-muted/20"
      )}
    >
      <div className="flex items-start justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className={cn("text-[9px] px-1.5 py-0.5 rounded font-medium", typeColors[strategy.type])}>
            {strategy.type.toUpperCase()}
          </span>
          {strategy.isActive && (
            <span className="flex items-center gap-1 text-[9px] text-emerald-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              Active
            </span>
          )}
        </div>
        <button
          onClick={(e) => {
            e.stopPropagation();
            onActivate(strategy.id, !strategy.isActive);
          }}
          className={cn(
            "p-1 rounded transition-colors",
            strategy.isActive ? "text-emerald-400 hover:bg-emerald-500/10" : "text-muted-foreground hover:text-foreground hover:bg-muted"
          )}
        >
          {strategy.isActive ? <Check className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
        </button>
      </div>

      <h4 className="text-sm font-semibold mb-1 truncate">{strategy.name}</h4>
      <p className="text-[10px] text-muted-foreground mb-2 line-clamp-2">{strategy.description}</p>

      <div className="flex items-center gap-3 text-[10px] text-muted-foreground mb-2">
        <span>v{strategy.version}</span>
        <span>•</span>
        <span>{strategy.lastModified}</span>
      </div>

      <div className="grid grid-cols-3 gap-2 pt-2 border-t border-border/50">
        <div className="text-center">
          <div className={cn("text-sm font-bold tabular-nums", strategy.performance.winRate >= 60 ? "text-emerald-400" : "text-amber-400")}>
            {strategy.performance.winRate}%
          </div>
          <div className="text-[9px] text-muted-foreground">Win Rate</div>
        </div>
        <div className="text-center">
          <div className="text-sm font-bold tabular-nums">{strategy.performance.profitFactor.toFixed(2)}</div>
          <div className="text-[9px] text-muted-foreground">PF</div>
        </div>
        <div className="text-center">
          <div className={cn("text-sm font-bold tabular-nums", strategy.performance.maxDrawdown <= 10 ? "text-emerald-400" : "text-red-400")}>
            {strategy.performance.maxDrawdown}%
          </div>
          <div className="text-[9px] text-muted-foreground">DD</div>
        </div>
      </div>
    </div>
  );
}
