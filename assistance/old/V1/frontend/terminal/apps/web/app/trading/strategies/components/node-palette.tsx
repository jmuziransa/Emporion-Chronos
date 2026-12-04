"use client";

import { cn } from "@/lib/utils";
import { ChevronDown, ChevronRight } from "lucide-react";
import { NODE_CATEGORIES } from "../data";

export function NodePaletteItem({ node, icon: Icon }: { node: typeof NODE_CATEGORIES[0]["nodes"][0]; icon: React.ElementType }) {
  return (
    <div
      draggable
      onDragStart={(e) => {
        e.dataTransfer.setData("text/plain", JSON.stringify(node));
        e.dataTransfer.effectAllowed = "copy";
      }}
      className="flex items-center gap-2 p-2 rounded border border-border/50 bg-muted/20 hover:bg-muted/40 hover:border-primary/30 cursor-grab active:cursor-grabbing transition-colors"
    >
      <Icon className="h-3.5 w-3.5 text-muted-foreground" />
      <span className="text-xs font-medium">{node.label}</span>
    </div>
  );
}

export function NodePaletteCategory({ category, isOpen, onToggle }: {
  category: typeof NODE_CATEGORIES[0];
  isOpen: boolean;
  onToggle: () => void;
}) {
  const Icon = category.icon;
  return (
    <div className="border-b border-border/50 last:border-0">
      <button
        onClick={onToggle}
        className="w-full flex items-center justify-between p-2 hover:bg-muted/20 transition-colors"
      >
        <div className="flex items-center gap-2">
          <Icon className="h-4 w-4 text-primary" />
          <span className="text-xs font-semibold">{category.label}</span>
        </div>
        {isOpen ? <ChevronDown className="h-3 w-3 text-muted-foreground" /> : <ChevronRight className="h-3 w-3 text-muted-foreground" />}
      </button>
      {isOpen && (
        <div className="p-2 pt-0 space-y-1">
          {category.nodes.map((node) => (
            <NodePaletteItem key={node.type} node={node} icon={node.icon} />
          ))}
        </div>
      )}
    </div>
  );
}
