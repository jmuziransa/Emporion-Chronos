"use client";
import { useState } from "react";
import { Search } from "lucide-react";
import { cn } from "@/lib/utils";
import type { SymbolData } from "../types";

function SymbolRow({ symbol, isActive, onClick }: { symbol: SymbolData; isActive: boolean; onClick: () => void }) {
  const isPositive = symbol.change >= 0;
  return (
    <div
      onClick={onClick}
      className={cn(
        "flex items-center justify-between px-3 py-2 cursor-pointer text-xs border-b border-border/50 transition-colors",
        isActive ? "bg-primary/10 border-l-2 border-l-primary" : "hover:bg-muted/30 border-l-2 border-l-transparent"
      )}
    >
      <div className="flex-1 min-w-0">
        <div className="font-semibold truncate">{symbol.symbol}</div>
        <div className="text-[10px] text-muted-foreground truncate">{symbol.name}</div>
      </div>
      <div className="text-right">
        <div className="font-mono tabular-nums">{symbol.price.toLocaleString()}</div>
        <div className={cn("text-[10px] tabular-nums", isPositive ? "text-emerald-500" : "text-red-500")}>
          {isPositive ? "+" : ""}{symbol.change}%
        </div>
      </div>
    </div>
  );
}

export function SymbolList({
  symbols,
  activeSymbol,
  onSelect,
}: {
  symbols: SymbolData[];
  activeSymbol: SymbolData;
  onSelect: (s: SymbolData) => void;
}) {
  const [search, setSearch] = useState("");

  const filtered = symbols.filter(
    (s) =>
      s.symbol.toLowerCase().includes(search.toLowerCase()) ||
      s.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="flex flex-col h-full border-r border-border">
      <div className="flex items-center gap-2 p-2 border-b border-border shrink-0">
        <Search className="h-3.5 w-3.5 text-muted-foreground" />
        <input
          type="text"
          placeholder="Search symbols..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="flex-1 bg-transparent text-xs placeholder:text-muted-foreground focus:outline-none"
        />
      </div>
      <div className="flex-1 overflow-y-auto">
        {filtered.map((symbol) => (
          <SymbolRow
            key={symbol.symbol}
            symbol={symbol}
            isActive={activeSymbol.symbol === symbol.symbol}
            onClick={() => onSelect(symbol)}
          />
        ))}
      </div>
    </div>
  );
}
