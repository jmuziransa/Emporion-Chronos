"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  Bell, Plus, X, Check, Clock, TrendingUp, TrendingDown,
  Activity, Target, AlertTriangle, Trash2, ToggleLeft, ToggleRight,
  Search, Filter, MoreHorizontal, Play, Pause
} from "lucide-react";

interface Alert {
  id: string;
  name: string;
  type: "price" | "indicator" | "pattern" | "time" | "system";
  symbol: string;
  condition: "above" | "below" | "crosses_above" | "crosses_below" | "equals";
  value: number;
  isActive: boolean;
  lastTriggered: string | null;
  createdAt: string;
}

const INITIAL_ALERTS: Alert[] = [
  { id: "al-1", name: "BTC hits $70K", type: "price", symbol: "BTCUSD", condition: "above", value: 70000, isActive: true, lastTriggered: null, createdAt: "2025-05-28" },
  { id: "al-2", name: "ETH drops below $3.2K", type: "price", symbol: "ETHUSD", condition: "below", value: 3200, isActive: true, lastTriggered: "2025-05-27 14:32", createdAt: "2025-05-25" },
  { id: "al-3", name: "SOL RSI oversold", type: "indicator", symbol: "SOLUSD", condition: "crosses_below", value: 30, isActive: false, lastTriggered: null, createdAt: "2025-05-20" },
  { id: "al-4", name: "BTC bullish divergence", type: "pattern", symbol: "BTCUSD", condition: "crosses_above", value: 0, isActive: true, lastTriggered: "2025-05-26 09:15", createdAt: "2025-05-15" },
  { id: "al-5", name: "London open check", type: "time", symbol: "EURUSD", condition: "equals", value: 0, isActive: true, lastTriggered: null, createdAt: "2025-05-10" },
];

export default function AlertsPage() {
  const [alerts, setAlerts] = useState(INITIAL_ALERTS);
  const [showCreate, setShowCreate] = useState(false);
  const [filter, setFilter] = useState<"all" | "active" | "inactive">("all");
  const [search, setSearch] = useState("");
  const [newAlert, setNewAlert] = useState({ name: "", type: "price" as Alert["type"], symbol: "", condition: "above" as Alert["condition"], value: "" });

  const toggleAlert = (id: string) => {
    setAlerts(prev => prev.map(a => a.id === id ? { ...a, isActive: !a.isActive } : a));
  };

  const deleteAlert = (id: string) => {
    setAlerts(prev => prev.filter(a => a.id !== id));
  };

  const handleCreate = async () => {
    const alert: Alert = {
      id: `al-${Date.now()}`,
      name: newAlert.name || `${newAlert.symbol} ${newAlert.condition} ${newAlert.value}`,
      type: newAlert.type,
      symbol: newAlert.symbol.toUpperCase(),
      condition: newAlert.condition,
      value: parseFloat(newAlert.value) || 0,
      isActive: true,
      lastTriggered: null,
      createdAt: new Date().toISOString().split("T")[0] ?? "",
    };
    setAlerts(prev => [alert, ...prev]);
    try {
      await fetch("http://localhost:8000/api/v1/alerts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ type: newAlert.type, symbol: newAlert.symbol.toUpperCase(), condition: newAlert.condition, value: parseFloat(newAlert.value) || 0, message: newAlert.name, is_active: true }),
      });
    } catch {}
    setShowCreate(false);
    setNewAlert({ name: "", type: "price", symbol: "", condition: "above", value: "" });
  };

  const filteredAlerts = alerts.filter(a => {
    if (filter === "active" && !a.isActive) return false;
    if (filter === "inactive" && a.isActive) return false;
    if (search && !a.name.toLowerCase().includes(search.toLowerCase()) && !a.symbol.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  const activeCount = alerts.filter(a => a.isActive).length;

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <Bell className="h-5 w-5 text-primary" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">Alerts</h1>
            <p className="text-xs text-muted-foreground">
              <span className="text-emerald-500 font-medium">{activeCount}</span> active of {alerts.length}
            </p>
          </div>
        </div>
        <button onClick={() => setShowCreate(true)} className="flex items-center gap-2 px-3 py-2 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary/90 transition-colors">
          <Plus className="h-4 w-4" />
          Create Alert
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Filters */}
        <div className="flex items-center gap-3">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
            <input type="text" placeholder="Search alerts..." value={search} onChange={e => setSearch(e.target.value)}
              className="w-full pl-9 pr-4 py-2 bg-muted/50 border border-border rounded-lg text-xs placeholder:text-muted-foreground focus:outline-none focus:border-primary/50" />
          </div>
          {(["all", "active", "inactive"] as const).map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={cn("px-3 py-1.5 rounded-lg text-xs font-medium transition-colors capitalize",
                filter === f ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground")}>
              {f} ({f === "all" ? alerts.length : f === "active" ? activeCount : alerts.length - activeCount})
            </button>
          ))}
        </div>

        {/* Alert Cards */}
        {filteredAlerts.map(alert => (
          <div key={alert.id} className={cn("bg-card border rounded-xl overflow-hidden transition-colors", alert.isActive ? "border-border" : "border-border/50 opacity-60")}>
            <div className="flex items-center justify-between px-5 py-4">
              <div className="flex items-center gap-4 flex-1">
                <button onClick={() => toggleAlert(alert.id)}
                  className={cn("p-1.5 rounded-lg transition-colors", alert.isActive ? "bg-emerald-500/10 text-emerald-500" : "bg-muted text-muted-foreground")}>
                  {alert.isActive ? <ToggleRight className="h-5 w-5" /> : <ToggleLeft className="h-5 w-5" />}
                </button>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm">{alert.name}</span>
                    {!alert.isActive && <span className="text-[9px] px-1.5 py-0.5 rounded bg-muted text-muted-foreground font-medium">Disabled</span>}
                  </div>
                  <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">{alert.symbol}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-muted/30 uppercase">{alert.type}</span>
                    <span>{alert.condition.replace("_", " ")} {alert.value > 0 ? alert.value : ""}</span>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3">
                {alert.lastTriggered && (
                  <div className="text-right text-[10px] text-muted-foreground">
                    <div>Last triggered</div>
                    <div>{alert.lastTriggered}</div>
                  </div>
                )}
                <button onClick={() => deleteAlert(alert.id)} className="p-1.5 rounded-md hover:bg-red-500/10 text-muted-foreground hover:text-red-400 transition-colors">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}

        {filteredAlerts.length === 0 && (
          <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
            <Bell className="h-12 w-12 mb-3 opacity-30" />
            <p className="text-lg font-medium">No alerts found</p>
            <p className="text-sm mt-1">Create an alert to get notified about market events</p>
          </div>
        )}
      </div>

      {/* Create Alert Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setShowCreate(false)} />
          <div className="relative bg-card border border-border rounded-2xl shadow-2xl w-full max-w-md mx-4 overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-border">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-lg bg-primary/10 flex items-center justify-center"><Plus className="h-5 w-5 text-primary" /></div>
                <div><h2 className="text-lg font-semibold">Create Alert</h2><p className="text-xs text-muted-foreground">Get notified when conditions are met</p></div>
              </div>
              <button onClick={() => setShowCreate(false)} className="p-1.5 rounded-md hover:bg-muted transition-colors text-muted-foreground"><X className="h-5 w-5" /></button>
            </div>
            <div className="px-6 py-5 space-y-4">
              <div>
                <label className="text-xs font-medium mb-1 block">Alert Name</label>
                <input type="text" placeholder="e.g. BTC hits $70K" value={newAlert.name} onChange={e => setNewAlert(f => ({ ...f, name: e.target.value }))}
                  className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50" />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-medium mb-1 block">Type</label>
                  <select value={newAlert.type} onChange={e => setNewAlert(f => ({ ...f, type: e.target.value as Alert["type"] }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50">
                    <option value="price">Price</option>
                    <option value="indicator">Indicator</option>
                    <option value="pattern">Pattern</option>
                    <option value="time">Time</option>
                    <option value="system">System</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Symbol</label>
                  <input type="text" placeholder="BTCUSD" value={newAlert.symbol} onChange={e => setNewAlert(f => ({ ...f, symbol: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-medium mb-1 block">Condition</label>
                  <select value={newAlert.condition} onChange={e => setNewAlert(f => ({ ...f, condition: e.target.value as Alert["condition"] }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50">
                    <option value="above">Above</option>
                    <option value="below">Below</option>
                    <option value="crosses_above">Crosses Above</option>
                    <option value="crosses_below">Crosses Below</option>
                    <option value="equals">Equals</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Value</label>
                  <input type="number" placeholder="0.00" value={newAlert.value} onChange={e => setNewAlert(f => ({ ...f, value: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
              </div>
            </div>
            <div className="px-6 py-4 border-t border-border flex items-center justify-end gap-3 bg-muted/20">
              <button onClick={() => setShowCreate(false)} className="px-4 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">Cancel</button>
              <button onClick={handleCreate} disabled={!newAlert.symbol}
                className={cn("px-6 py-2 rounded-lg text-sm font-semibold flex items-center gap-2 transition-all",
                  newAlert.symbol ? "bg-primary text-primary-foreground hover:bg-primary/90" : "bg-muted text-muted-foreground cursor-not-allowed")}>
                <Bell className="h-4 w-4" /> Create Alert
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
