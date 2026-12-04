"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { Search } from "lucide-react";
import { StrategyCard } from "../components/strategy-card";

export function LibraryView({ strategies: initialStrategies }: { strategies: any[] }) {
  const [strategies, setStrategies] = useState(initialStrategies);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedStrategy, setSelectedStrategy] = useState<any>(null);

  const handleActivate = async (id: string, active: boolean) => {
    setStrategies(prev => prev.map((s: any) => s.id === id ? { ...s, isActive: active } : s));
    try {
      await fetch(`http://localhost:8000/api/v1/strategies/${id}/deploy`, { method: "POST" });
    } catch {}
  };

  const filteredStrategies = strategies.filter((s: any) =>
    (s.name || "").toLowerCase().includes(searchQuery.toLowerCase()) ||
    (s.description || "").toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="flex-1 flex overflow-hidden">
      <div className="w-64 border-r border-border flex flex-col bg-card/30">
        <div className="p-3 border-b border-border">
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
            <input type="text" placeholder="Search strategies..." value={searchQuery} onChange={e => setSearchQuery(e.target.value)}
              className="w-full pl-8 pr-3 py-2 bg-muted/50 border border-border rounded-lg text-xs placeholder:text-muted-foreground focus:outline-none focus:border-primary/50" />
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-3 space-y-1">
          <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2 px-1">Categories</div>
          {["All", "ICT/SMC", "Indicators", "ML Models", "Hybrid"].map((cat) => (
            <button key={cat}
              className={cn("w-full flex items-center justify-between px-2 py-1.5 rounded text-xs transition-colors",
                cat === "All" ? "bg-primary/10 text-primary font-medium" : "text-muted-foreground hover:bg-muted/50")}>
              {cat}
              {cat === "All" && <span className="text-[10px] bg-muted px-1.5 py-0.5 rounded">{strategies.length}</span>}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {filteredStrategies.length === 0 ? (
          <div className="flex items-center justify-center h-full text-muted-foreground">
            <div className="text-center">
              <p className="text-lg font-medium">No strategies found</p>
              <p className="text-sm mt-1">Create one using the Builder tab</p>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
            {filteredStrategies.map((strategy: any) => (
              <StrategyCard
                key={strategy.id}
                strategy={strategy}
                isSelected={selectedStrategy?.id === strategy.id}
                onClick={() => setSelectedStrategy(strategy)}
                onActivate={handleActivate}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
