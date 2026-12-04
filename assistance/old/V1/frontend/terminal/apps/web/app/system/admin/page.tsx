"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  Radio, Settings, Database, Cpu, Activity, RefreshCw,
  Server, Cable, Play, Square, Plus, X, Check,
  Edit3, Save, AlertTriangle, Globe, Link, Terminal
} from "lucide-react";

export default function SystemAdminPage() {
  const [activeTab, setActiveTab] = useState<"symbols" | "brokers" | "ingestion" | "storage">("symbols");
  const [editingMapping, setEditingMapping] = useState(false);

  const symbolMappings = [
    { broker: "mt5", brokerSymbol: "XAUUSDm", canonical: "XAUUSD", class: "metals" },
    { broker: "mt5", brokerSymbol: "GOLD", canonical: "XAUUSD", class: "metals" },
    { broker: "mt5", brokerSymbol: "BTCUSDT", canonical: "BTCUSD", class: "crypto" },
    { broker: "mt5", brokerSymbol: "EURUSDm", canonical: "EURUSD", class: "forex" },
    { broker: "exness", brokerSymbol: "XAUUSD", canonical: "XAUUSD", class: "metals" },
    { broker: "exness", brokerSymbol: "BTCUSD", canonical: "BTCUSD", class: "crypto" },
    { broker: "binance", brokerSymbol: "BTCUSDT", canonical: "BTCUSD", class: "crypto" },
    { broker: "binance", brokerSymbol: "ETHUSDT", canonical: "ETHUSD", class: "crypto" },
  ];

  const terminals = [
    { name: "HFT", path: "C:/MT5/terminals/hft/terminal64.exe", login: 12345, status: "online" as const },
    { name: "PE", path: "C:/MT5/terminals/pe/terminal64.exe", login: 67890, status: "offline" as const },
  ];

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <Radio className="h-5 w-5 text-primary" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">Admin Panel</h1>
            <p className="text-xs text-muted-foreground">Manage system configuration, symbols, brokers, and ingestion</p>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1 px-4 pt-3 bg-muted/20 border-b border-border">
        {[
          { id: "symbols" as const, label: "Symbol Mapping", icon: Globe },
          { id: "brokers" as const, label: "Brokers", icon: Cable },
          { id: "ingestion" as const, label: "Ingestion", icon: Activity },
          { id: "storage" as const, label: "Storage", icon: Database },
        ].map(tab => (
          <button key={tab.id} onClick={() => setActiveTab(tab.id)}
            className={cn("flex items-center gap-2 px-4 py-2.5 text-xs font-medium border-b-2 transition-colors",
              activeTab === tab.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
            <tab.icon className="h-3.5 w-3.5" />
            {tab.label}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {activeTab === "symbols" && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold">Symbol Mappings</h3>
              <button onClick={() => setEditingMapping(!editingMapping)}
                className={cn("flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors",
                  editingMapping ? "bg-emerald-500/10 text-emerald-500" : "bg-muted/50 text-muted-foreground hover:text-foreground")}>
                {editingMapping ? <Check className="h-3.5 w-3.5" /> : <Edit3 className="h-3.5 w-3.5" />}
                {editingMapping ? "Done" : "Edit"}
              </button>
            </div>
            <p className="text-[10px] text-muted-foreground">Map broker-specific symbols to canonical system symbols. All frontend and storage uses canonical symbols only.</p>
            <div className="bg-card border border-border rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-[10px] text-muted-foreground uppercase tracking-wider bg-muted/20">
                    <th className="text-left px-4 py-3 font-medium">Broker</th>
                    <th className="text-left px-4 py-3 font-medium">Broker Symbol</th>
                    <th className="text-left px-4 py-3 font-medium">Canonical</th>
                    <th className="text-left px-4 py-3 font-medium">Asset Class</th>
                  </tr>
                </thead>
                <tbody>
                  {symbolMappings.map((m, i) => (
                    <tr key={i} className="border-b border-border/50 hover:bg-muted/20">
                      <td className="px-4 py-3 text-xs font-medium capitalize">{m.broker}</td>
                      <td className="px-4 py-3 text-xs font-mono">{m.brokerSymbol}</td>
                      <td className="px-4 py-3 text-xs font-mono text-primary">{m.canonical}</td>
                      <td className="px-4 py-3 text-xs capitalize">{m.class}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {activeTab === "brokers" && (
          <div className="space-y-4">
            <h3 className="text-sm font-semibold">MT5 Terminals</h3>
            <p className="text-[10px] text-muted-foreground">Manage connected MetaTrader 5 terminal instances.</p>
            {terminals.map(t => (
              <div key={t.name} className="bg-card border border-border rounded-xl p-4">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-3">
                    <Terminal className="h-5 w-5 text-primary" />
                    <div>
                      <h4 className="text-sm font-semibold">{t.name} Terminal</h4>
                      <span className={cn("text-[10px] px-1.5 py-0.5 rounded font-medium inline-flex items-center gap-1 mt-0.5",
                        t.status === "online" ? "bg-emerald-500/10 text-emerald-500" : "bg-red-500/10 text-red-500")}>
                        <span className={cn("w-1.5 h-1.5 rounded-full", t.status === "online" ? "bg-emerald-500" : "bg-red-500")} />
                        {t.status}
                      </span>
                    </div>
                  </div>
                  <button className={cn("flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors",
                    t.status === "online" ? "bg-red-500/10 text-red-500 hover:bg-red-500/20" : "bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20")}>
                    {t.status === "online" ? <><Square className="h-3 w-3" /> Disconnect</> : <><Play className="h-3 w-3" /> Connect</>}
                  </button>
                </div>
                <div className="grid grid-cols-3 gap-4 text-xs">
                  <div>
                    <label className="text-[10px] text-muted-foreground block">Path</label>
                    <input type="text" defaultValue={t.path} className="w-full mt-1 px-2 py-1.5 bg-muted/50 border border-border rounded text-xs font-mono focus:outline-none focus:border-primary/50" />
                  </div>
                  <div>
                    <label className="text-[10px] text-muted-foreground block">Login</label>
                    <input type="text" defaultValue={t.login} className="w-full mt-1 px-2 py-1.5 bg-muted/50 border border-border rounded text-xs font-mono focus:outline-none focus:border-primary/50" />
                  </div>
                  <div>
                    <label className="text-[10px] text-muted-foreground block">Server</label>
                    <input type="text" defaultValue="Exness-MT5" className="w-full mt-1 px-2 py-1.5 bg-muted/50 border border-border rounded text-xs font-mono focus:outline-none focus:border-primary/50" />
                  </div>
                </div>
              </div>
            ))}
            <button className="flex items-center gap-2 px-4 py-2.5 bg-muted/50 hover:bg-muted border border-border rounded-lg text-xs font-medium transition-colors w-full justify-center">
              <Plus className="h-4 w-4" /> Add Terminal
            </button>
          </div>
        )}

        {activeTab === "ingestion" && (
          <div className="space-y-4">
            <h3 className="text-sm font-semibold">Ingestion Control</h3>
            <div className="bg-card border border-border rounded-xl p-4 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className={cn("w-2 h-2 rounded-full animate-pulse bg-emerald-500")} />
                  <div>
                    <span className="text-sm font-medium">Ingestion Pipeline</span>
                    <p className="text-[10px] text-muted-foreground">Running · Uptime: 14d 3h 22m</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button className="px-3 py-1.5 bg-red-500/10 text-red-500 rounded-lg text-xs font-medium hover:bg-red-500/20 transition-colors flex items-center gap-1.5">
                    <Square className="h-3 w-3" /> Stop
                  </button>
                  <button className="px-3 py-1.5 bg-primary/10 text-primary rounded-lg text-xs font-medium hover:bg-primary/20 transition-colors flex items-center gap-1.5">
                    <RefreshCw className="h-3 w-3" /> Restart
                  </button>
                  <button className="px-3 py-1.5 bg-amber-500/10 text-amber-500 rounded-lg text-xs font-medium hover:bg-amber-500/20 transition-colors flex items-center gap-1.5">
                    <Activity className="h-3 w-3" /> Force Recovery
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
                {[
                  { label: "Symbols", value: "6" },
                  { label: "Timeframe", value: "1m" },
                  { label: "Update Interval", value: "60s" },
                  { label: "Last Sync", value: "2s ago" },
                ].map(s => (
                  <div key={s.label} className="bg-muted/20 rounded-lg p-3">
                    <div className="text-[10px] text-muted-foreground">{s.label}</div>
                    <div className="text-sm font-bold mt-0.5">{s.value}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {activeTab === "storage" && (
          <div className="space-y-4">
            <h3 className="text-sm font-semibold">Storage Settings</h3>
            <div className="bg-card border border-border rounded-xl p-4 space-y-3">
              <div>
                <label className="text-xs font-medium mb-1 block">Base Path</label>
                <input type="text" defaultValue="D:/Projects/Trading Bot/database" className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-xs font-mono focus:outline-none focus:border-primary/50" />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-medium mb-1 block">Parquet Compression</label>
                  <select defaultValue="snappy" className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-xs focus:outline-none focus:border-primary/50">
                    <option>snappy</option><option>gzip</option><option>zstd</option><option>none</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Max History (days)</label>
                  <input type="number" defaultValue="365" className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-xs focus:outline-none focus:border-primary/50" />
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
