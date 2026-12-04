"use client";
import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export function OrderForm() {
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [orderType, setOrderType] = useState<"LIMIT" | "MARKET" | "STOP">("LIMIT");
  const [price, setPrice] = useState("68420.50");
  const [amount, setAmount] = useState("");
  const [leverage, setLeverage] = useState("10");

  const total = price && amount ? (parseFloat(price) * parseFloat(amount)).toFixed(2) : "0.00";

  return (
    <div className="flex flex-col h-full bg-card">
      <div className="px-3 py-2 border-b border-border bg-card/50 flex items-center justify-between shrink-0">
        <span className="text-xs font-semibold">Order Entry</span>
        <div className="flex items-center gap-1">
          <span className="text-[10px] text-muted-foreground">Cross</span>
          <button className="p-0.5 rounded hover:bg-muted"><ChevronDown className="h-3 w-3" /></button>
        </div>
      </div>
      <div className="flex-1 overflow-auto">
        <div className="flex p-1 gap-1">
          <button
            onClick={() => setSide("BUY")}
            className={cn(
              "flex-1 py-2 text-xs font-semibold rounded transition-colors",
              side === "BUY" ? "bg-emerald-500 text-white" : "bg-muted text-muted-foreground hover:text-foreground"
            )}
          >
            BUY / LONG
          </button>
          <button
            onClick={() => setSide("SELL")}
            className={cn(
              "flex-1 py-2 text-xs font-semibold rounded transition-colors",
              side === "SELL" ? "bg-red-500 text-white" : "bg-muted text-muted-foreground hover:text-foreground"
            )}
          >
            SELL / SHORT
          </button>
        </div>

        <div className="flex gap-1 px-2 pt-2">
          {(["LIMIT", "MARKET", "STOP"] as const).map((type) => (
            <button
              key={type}
              onClick={() => setOrderType(type)}
              className={cn(
                "flex-1 py-1.5 text-[10px] font-medium rounded transition-colors",
                orderType === type ? "bg-primary/20 text-primary" : "text-muted-foreground hover:bg-muted"
              )}
            >
              {type}
            </button>
          ))}
        </div>

        <div className="p-3 space-y-3">
          <div>
            <label className="text-[10px] text-muted-foreground uppercase font-medium">Price</label>
            <div className="flex items-center mt-1">
              <input
                type="text"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                className="flex-1 bg-muted/50 border border-border rounded-l px-2 py-1.5 text-xs font-mono focus:outline-none focus:border-primary/50"
              />
              <span className="px-2 py-1.5 bg-muted border border-l-0 border-border rounded-r text-[10px] text-muted-foreground">USD</span>
            </div>
          </div>

          <div>
            <label className="text-[10px] text-muted-foreground uppercase font-medium">Amount</label>
            <div className="flex items-center mt-1">
              <input
                type="text"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="0.00"
                className="flex-1 bg-muted/50 border border-border rounded-l px-2 py-1.5 text-xs font-mono focus:outline-none focus:border-primary/50"
              />
              <span className="px-2 py-1.5 bg-muted border border-l-0 border-border rounded-r text-[10px] text-muted-foreground">BTC</span>
            </div>
          </div>

          <div>
            <label className="text-[10px] text-muted-foreground uppercase font-medium">Leverage</label>
            <div className="flex items-center gap-2 mt-1">
              <input
                type="range"
                min="1"
                max="100"
                value={leverage}
                onChange={(e) => setLeverage(e.target.value)}
                className="flex-1 accent-primary"
              />
              <span className="text-xs font-mono w-10 text-right">{leverage}x</span>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-1">
            {["25%", "50%", "75%", "100%"].map((pct) => (
              <button key={pct} className="py-1 text-[10px] bg-muted hover:bg-muted/80 rounded text-muted-foreground transition-colors">
                {pct}
              </button>
            ))}
          </div>

          <div className="pt-2 border-t border-border">
            <div className="flex justify-between text-[10px] mb-1">
              <span className="text-muted-foreground">Available</span>
              <span className="font-mono">$124,532.45</span>
            </div>
            <div className="flex justify-between text-[10px] mb-1">
              <span className="text-muted-foreground">Margin Required</span>
              <span className="font-mono">${(parseFloat(total) / parseFloat(leverage || "1")).toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-[10px]">
              <span className="text-muted-foreground">Total</span>
              <span className="font-mono font-semibold">${parseFloat(total).toLocaleString()}</span>
            </div>
          </div>

          <button
            className={cn(
              "w-full py-2.5 rounded text-xs font-semibold transition-colors",
              side === "BUY" ? "bg-emerald-500 hover:bg-emerald-600 text-white" : "bg-red-500 hover:bg-red-600 text-white"
            )}
          >
            {side === "BUY" ? "Buy / Long" : "Sell / Short"} BTCUSD
          </button>
        </div>
      </div>
    </div>
  );
}
