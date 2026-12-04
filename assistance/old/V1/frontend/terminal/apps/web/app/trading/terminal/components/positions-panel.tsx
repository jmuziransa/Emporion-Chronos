"use client";
import { Bot, MoreHorizontal } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Position, Order } from "../types";

function PositionRow({ position }: { position: Position }) {
  const isPositive = position.pnl >= 0;
  return (
    <div className="grid grid-cols-7 gap-2 px-3 py-2 text-[10px] border-b border-border/50 hover:bg-muted/20">
      <div className="font-medium">{position.symbol}</div>
      <div className={cn(position.side === "LONG" ? "text-emerald-500" : "text-red-500")}>{position.side}</div>
      <div className="font-mono tabular-nums">{position.size}</div>
      <div className="font-mono tabular-nums">{position.entryPrice.toLocaleString()}</div>
      <div className="font-mono tabular-nums">{position.markPrice.toLocaleString()}</div>
      <div className={cn("font-mono tabular-nums font-semibold", isPositive ? "text-emerald-500" : "text-red-500")}>
        {isPositive ? "+" : ""}{position.pnl.toFixed(2)}
      </div>
      <div className={cn("font-mono tabular-nums", isPositive ? "text-emerald-500" : "text-red-500")}>
        {isPositive ? "+" : ""}{position.pnlPercent.toFixed(2)}%
      </div>
    </div>
  );
}

function OrderRow({ order }: { order: Order }) {
  return (
    <div className="grid grid-cols-7 gap-2 px-3 py-2 text-[10px] border-b border-border/50 hover:bg-muted/20">
      <div className="font-medium">{order.symbol}</div>
      <div className={cn(order.side === "BUY" ? "text-emerald-500" : "text-red-500")}>{order.side}</div>
      <div className="text-muted-foreground">{order.type}</div>
      <div className="font-mono tabular-nums">{order.price.toLocaleString()}</div>
      <div className="font-mono tabular-nums">{order.amount}</div>
      <div className="font-mono tabular-nums">{order.filled}/{order.amount}</div>
      <div className={cn(
        "font-mono",
        order.status === "FILLED" ? "text-emerald-500" :
        order.status === "OPEN" ? "text-amber-500" : "text-muted-foreground"
      )}>{order.status}</div>
    </div>
  );
}

const TABS = [
  { id: "positions" as const, label: "Positions" },
  { id: "orders" as const, label: "Open Orders" },
  { id: "history" as const, label: "History" },
];

export function PositionsPanel({
  positions,
  orders,
  activeTab,
  onTabChange,
}: {
  positions: Position[];
  orders: Order[];
  activeTab: "positions" | "orders" | "history";
  onTabChange: (tab: "positions" | "orders" | "history") => void;
}) {
  const openOrdersCount = orders.filter((o) => o.status === "OPEN").length;

  const tabCounts: Record<string, number> = {
    positions: positions.length,
    orders: openOrdersCount,
    history: 0,
  };

  return (
    <div className="flex flex-col h-full bg-card border-t border-border">
      <div className="flex items-center justify-between px-3 py-2 border-b border-border bg-card/50 shrink-0">
        <div className="flex items-center gap-1">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => onTabChange(tab.id)}
              className={cn(
                "px-3 py-1 text-[10px] font-medium rounded transition-colors flex items-center gap-1.5",
                activeTab === tab.id ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted"
              )}
            >
              {tab.label}
              {(tabCounts[tab.id] ?? 0) > 0 && (
                <span className="bg-muted px-1 rounded text-[9px]">{tabCounts[tab.id]}</span>
              )}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <button className="p-1 rounded hover:bg-muted transition-colors"><Bot className="h-3.5 w-3.5 text-muted-foreground" /></button>
          <button className="p-1 rounded hover:bg-muted transition-colors"><MoreHorizontal className="h-3.5 w-3.5 text-muted-foreground" /></button>
        </div>
      </div>
      <div className="flex-1 overflow-auto">
        {activeTab === "positions" && (
          <>
            <div className="grid grid-cols-7 gap-2 px-3 py-1.5 text-[10px] font-medium text-muted-foreground uppercase border-b border-border bg-muted/20">
              <div>Symbol</div><div>Side</div><div>Size</div><div>Entry</div><div>Mark</div><div>PNL ($)</div><div>PNL (%)</div>
            </div>
            {positions.map((p) => <PositionRow key={p.id} position={p} />)}
          </>
        )}
        {activeTab === "orders" && (
          <>
            <div className="grid grid-cols-7 gap-2 px-3 py-1.5 text-[10px] font-medium text-muted-foreground uppercase border-b border-border bg-muted/20">
              <div>Symbol</div><div>Side</div><div>Type</div><div>Price</div><div>Amount</div><div>Filled</div><div>Status</div>
            </div>
            {orders.map((o) => <OrderRow key={o.id} order={o} />)}
          </>
        )}
        {activeTab === "history" && (
          <div className="flex items-center justify-center h-32 text-muted-foreground text-xs">No trade history yet</div>
        )}
      </div>
    </div>
  );
}
