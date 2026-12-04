"use client";
import { Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AiInsight } from "../types";

function AiInsightCard({ insight }: { insight: AiInsight }) {
  const typeColors: Record<string, string> = {
    SIGNAL: "bg-blue-500/10 text-blue-400 border-blue-500/30",
    PATTERN: "bg-purple-500/10 text-purple-400 border-purple-500/30",
    RISK: "bg-red-500/10 text-red-400 border-red-500/30",
    OPPORTUNITY: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  };

  return (
    <div className="p-2.5 border-b border-border/50 hover:bg-muted/20 transition-colors">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={cn("text-[9px] px-1.5 py-0.5 rounded border font-medium", typeColors[insight.type])}>
            {insight.type}
          </span>
          <span className="text-[10px] text-muted-foreground">{insight.timestamp}</span>
        </div>
        <div className="flex items-center gap-1">
          <Sparkles className="h-3 w-3 text-amber-400" />
          <span className="text-[10px] font-medium">{insight.confidence}%</span>
        </div>
      </div>
      <h4 className="text-xs font-semibold mt-1.5">{insight.title}</h4>
      <p className="text-[10px] text-muted-foreground mt-0.5 leading-relaxed">{insight.description}</p>
    </div>
  );
}

export function AiInsights({ insights }: { insights: AiInsight[] }) {
  return (
    <div className="flex flex-col h-full bg-card">
      <div className="px-3 py-2 border-b border-border bg-card/50 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <Sparkles className="h-3.5 w-3.5 text-amber-400" />
          <span className="text-xs font-semibold">AI Insights</span>
        </div>
        <div className="flex items-center gap-1">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-[10px] text-muted-foreground">Live</span>
        </div>
      </div>
      <div className="flex-1 overflow-auto">
        {insights.map((insight) => (
          <AiInsightCard key={insight.id} insight={insight} />
        ))}
      </div>
    </div>
  );
}
