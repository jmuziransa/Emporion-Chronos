"use client";

import { useState } from "react";
import { Panel, Group as PanelGroup, Separator as PanelResizeHandle } from "react-resizable-panels";
import { Monitor, LayoutGrid, Settings } from "lucide-react";
import { cn } from "@/lib/utils";
import { SymbolList } from "./components/symbol-list";
import { ChartPanel } from "./components/chart-panel";
import { PositionsPanel } from "./components/positions-panel";
import { OrderForm } from "./components/order-form";
import { AiInsights } from "./components/ai-insights";
import { SYMBOLS, POSITIONS, ORDERS, AI_INSIGHTS, generateChartData } from "./data";

export default function TradingTerminalPage() {
  const [activeSymbol, setActiveSymbol] = useState(SYMBOLS[0]!);
  const [activeTab, setActiveTab] = useState<"positions" | "orders" | "history">("positions");
  const [chartData] = useState(() => generateChartData());

  const totalPnl = POSITIONS.reduce((sum, p) => sum + p.pnl, 0);

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Monitor className="h-4 w-4 text-primary" />
            <span className="text-sm font-semibold">Trading Terminal</span>
          </div>
          <div className="h-4 w-px bg-border" />
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold">{activeSymbol.symbol}</span>
            <span className="text-xs text-muted-foreground">{activeSymbol.name}</span>
            <span className={cn(
              "text-xs font-medium tabular-nums",
              activeSymbol.change >= 0 ? "text-emerald-500" : "text-red-500"
            )}>
              {activeSymbol.change >= 0 ? "+" : ""}{activeSymbol.change}%
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-4 text-xs mr-4">
            <div className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Unrealized PNL:</span>
              <span className={cn("font-mono font-semibold tabular-nums", totalPnl >= 0 ? "text-emerald-500" : "text-red-500")}>
                {totalPnl >= 0 ? "+" : ""}${totalPnl.toFixed(2)}
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Positions:</span>
              <span className="font-mono font-semibold">{POSITIONS.length}</span>
            </div>
          </div>
          <button className="p-1.5 rounded hover:bg-muted transition-colors">
            <LayoutGrid className="h-4 w-4" />
          </button>
          <button className="p-1.5 rounded hover:bg-muted transition-colors">
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Main resizable panels */}
      <div className="flex-1 min-h-0 relative">
        <PanelGroup orientation="horizontal">
          {/* Left: Symbol List */}
          <Panel defaultSize={15} minSize={10} maxSize={25} className="!overflow-hidden">
            <SymbolList
              symbols={SYMBOLS}
              activeSymbol={activeSymbol}
              onSelect={setActiveSymbol}
            />
          </Panel>

          <PanelResizeHandle className="w-[5px] bg-border hover:bg-primary/40 active:bg-primary/60 transition-colors cursor-col-resize shrink-0" />

          {/* Center: Chart + Positions */}
          <Panel defaultSize={55} minSize={30} className="!overflow-hidden">
            <PanelGroup orientation="vertical" style={{ height: '100%' }}>
              <Panel defaultSize={70} minSize={30} className="!overflow-hidden">
                <ChartPanel chartData={chartData} />
              </Panel>
              <PanelResizeHandle className="h-[6px] bg-border hover:bg-primary/40 active:bg-primary/60 transition-colors cursor-row-resize shrink-0" />
              <Panel defaultSize={30} minSize={15} className="!overflow-hidden">
                <PositionsPanel
                  positions={POSITIONS}
                  orders={ORDERS}
                  activeTab={activeTab}
                  onTabChange={setActiveTab}
                />
              </Panel>
            </PanelGroup>
          </Panel>

          <PanelResizeHandle className="w-[5px] bg-border hover:bg-primary/40 active:bg-primary/60 transition-colors cursor-col-resize shrink-0" />

          {/* Right: Order Form + AI Insights */}
          <Panel defaultSize={30} minSize={20} maxSize={40} className="!overflow-hidden">
            <div className="flex flex-col h-full border-l border-border">
              <PanelGroup orientation="vertical" style={{ height: '100%' }}>
                <Panel defaultSize={55} minSize={25} className="!overflow-hidden">
                  <OrderForm />
                </Panel>
                <PanelResizeHandle className="h-[6px] bg-border hover:bg-primary/40 active:bg-primary/60 transition-colors cursor-row-resize shrink-0" />
                <Panel defaultSize={45} minSize={20} className="!overflow-hidden">
                  <AiInsights insights={AI_INSIGHTS} />
                </Panel>
              </PanelGroup>
            </div>
          </Panel>
        </PanelGroup>
      </div>
    </div>
  );
}
