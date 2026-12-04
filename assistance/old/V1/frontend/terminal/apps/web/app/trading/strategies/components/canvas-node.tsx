"use client";

import { cn } from "@/lib/utils";
import { MoreHorizontal } from "lucide-react";
import { StrategyNode } from "../types";

const categoryColors = {
  indicator: "border-blue-500/50 bg-blue-500/5",
  condition: "border-amber-500/50 bg-amber-500/5",
  action: "border-emerald-500/50 bg-emerald-500/5",
  risk: "border-red-500/50 bg-red-500/5",
  ml: "border-purple-500/50 bg-purple-500/5",
  ict: "border-violet-500/50 bg-violet-500/5",
};

export function CanvasNode({
  node, isSelected, onClick, onPortMouseDown, onPortMouseUp
}: {
  node: StrategyNode;
  isSelected: boolean;
  onClick: () => void;
  onPortMouseDown: (portId: string, nodeId: string, type: "input" | "output") => void;
  onPortMouseUp: (portId: string, nodeId: string, type: "input" | "output") => void;
}) {
  const WIDTH = 160;

  return (
    <div
      onClick={onClick}
      className={cn(
        "absolute rounded-lg border p-2.5 cursor-pointer transition-all shadow-sm",
        categoryColors[node.category],
        isSelected ? "ring-2 ring-primary/50 shadow-lg" : "hover:shadow-md"
      )}
      style={{ left: node.x, top: node.y, width: WIDTH }}
    >
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">{node.category}</span>
        <button className="text-muted-foreground hover:text-foreground">
          <MoreHorizontal className="h-3 w-3" />
        </button>
      </div>
      <div className="text-xs font-medium mb-2">{node.label}</div>

      <div className="space-y-1 relative">
        {node.inputs.map((input, i) => (
          <div key={i} className="flex items-center justify-between text-[9px] relative group/input">
            <div className="flex items-center gap-1">
              <div
                className="w-2 h-2 rounded-full bg-emerald-500/70 hover:bg-emerald-400 cursor-crosshair shrink-0"
                onMouseDown={(e) => { e.stopPropagation(); onPortMouseDown(`in-${node.id}-${i}`, node.id, "input"); }}
                onMouseUp={(e) => { e.stopPropagation(); onPortMouseUp(`in-${node.id}-${i}`, node.id, "input"); }}
              />
              <span className="text-muted-foreground">{input.name}</span>
            </div>
            <span className="font-mono bg-muted/50 px-1 rounded">{String(input.value)}</span>
          </div>
        ))}
        <div className="flex items-center gap-1 text-[9px] text-muted-foreground/50 mt-1 pt-1 border-t border-border/30">
          <div
            className="w-2 h-2 rounded-full bg-blue-500/70 hover:bg-blue-400 cursor-crosshair shrink-0"
            onMouseDown={(e) => { e.stopPropagation(); onPortMouseDown(`out-${node.id}`, node.id, "output"); }}
            onMouseUp={(e) => { e.stopPropagation(); onPortMouseUp(`out-${node.id}`, node.id, "output"); }}
          />
          output
        </div>
      </div>
    </div>
  );
}
