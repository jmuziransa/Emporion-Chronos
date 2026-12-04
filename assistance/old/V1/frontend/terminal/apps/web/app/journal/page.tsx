"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  BookMarked, Plus, TrendingUp, TrendingDown, Search,
  Filter, X, Save, Calendar, Tag, DollarSign,
  BarChart3, Activity, Target, Download, Trash2
} from "lucide-react";

interface JournalEntry {
  id: string;
  symbol: string;
  direction: "long" | "short";
  entryPrice: number;
  exitPrice: number;
  quantity: number;
  pnl: number;
  fees: number;
  tags: string[];
  notes: string;
  date: string;
}

const INITIAL_ENTRIES: JournalEntry[] = [
  { id: "je-1", symbol: "BTCUSD", direction: "long", entryPrice: 67200, exitPrice: 68420.50, quantity: 0.5, pnl: 610.25, fees: 2.50, tags: ["scalping", "BTC"], notes: "TP hit at resistance level. ICT order block play.", date: "2025-05-28" },
  { id: "je-2", symbol: "ETHUSD", direction: "short", entryPrice: 3580, exitPrice: 3520.75, quantity: 5, pnl: -296.25, fees: 1.80, tags: ["swing", "ETH"], notes: "Stopped out. Breakout above resistance invalidated the setup.", date: "2025-05-27" },
  { id: "je-3", symbol: "SOLUSD", direction: "long", entryPrice: 168.50, exitPrice: 178.25, quantity: 100, pnl: 975.00, fees: 3.20, tags: ["momentum", "SOL"], notes: "Momentum breakout on high volume. Perfect entry.", date: "2025-05-27" },
  { id: "je-4", symbol: "XAUUSD", direction: "long", entryPrice: 2330, exitPrice: 2345.80, quantity: 2, pnl: 316.00, fees: 1.50, tags: ["forex", "gold"], notes: "Slow grind up. Held through US session.", date: "2025-05-26" },
  { id: "je-5", symbol: "BTCUSD", direction: "short", entryPrice: 69000, exitPrice: 68420, quantity: 0.3, pnl: 174.00, fees: 1.20, tags: ["scalping", "BTC"], notes: "Quick scalp on rejection from resistance.", date: "2025-05-26" },
];

export default function JournalPage() {
  const [entries, setEntries] = useState(INITIAL_ENTRIES);
  const [showForm, setShowForm] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [tagFilter, setTagFilter] = useState<string | null>(null);
  const [form, setForm] = useState({ symbol: "", direction: "long" as "long" | "short", entryPrice: "", exitPrice: "", quantity: "", pnl: "", fees: "", tags: "", notes: "", date: new Date().toISOString().split("T")[0] ?? "" });

  const totalPnl = entries.reduce((s, e) => s + e.pnl, 0);
  const winCount = entries.filter(e => e.pnl > 0).length;
  const winRate = entries.length > 0 ? (winCount / entries.length * 100).toFixed(1) : "0";

  const allTags = [...new Set(entries.flatMap(e => e.tags))];

  const filteredEntries = entries.filter(e => {
    if (searchQuery && !e.symbol.toLowerCase().includes(searchQuery.toLowerCase()) && !e.notes.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    if (tagFilter && !e.tags.includes(tagFilter)) return false;
    return true;
  });

  const handleSubmit = async () => {
    const entry: JournalEntry = {
      id: `je-${Date.now()}`,
      symbol: form.symbol.toUpperCase(),
      direction: form.direction,
      entryPrice: parseFloat(form.entryPrice),
      exitPrice: parseFloat(form.exitPrice),
      quantity: parseFloat(form.quantity),
      pnl: parseFloat(form.pnl),
      fees: parseFloat(form.fees || "0"),
      tags: form.tags.split(",").map(t => t.trim()).filter(Boolean),
      notes: form.notes,
      date: form.date,
    };
    setEntries(prev => [entry, ...prev]);
    try {
      await fetch("http://localhost:8000/api/v1/journal", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: entry.symbol, direction: entry.direction, entry_price: entry.entryPrice, exit_price: entry.exitPrice, quantity: entry.quantity, pnl: entry.pnl, fees: entry.fees, tags: entry.tags.join(","), notes: entry.notes, date: entry.date }),
      });
    } catch {}
    setShowForm(false);
    setForm({ symbol: "", direction: "long", entryPrice: "", exitPrice: "", quantity: "", pnl: "", fees: "", tags: "", notes: "", date: new Date().toISOString().split("T")[0] ?? "" });
  };

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <BookMarked className="h-5 w-5 text-primary" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">Trading Journal</h1>
            <p className="text-xs text-muted-foreground">Track, analyze, and improve your trading performance</p>
          </div>
        </div>
        <button onClick={() => setShowForm(true)} className="flex items-center gap-2 px-3 py-2 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary/90 transition-colors">
          <Plus className="h-4 w-4" />
          New Entry
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Performance Summary */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            { label: "Total PnL", value: `${totalPnl >= 0 ? "+" : ""}$${totalPnl.toLocaleString()}`, icon: DollarSign, up: totalPnl >= 0 },
            { label: "Win Rate", value: `${winRate}%`, icon: Activity, up: parseFloat(winRate) >= 50 },
            { label: "Total Trades", value: entries.length.toString(), icon: BarChart3, up: true },
            { label: "Avg PnL/Trade", value: `${(totalPnl / entries.length).toFixed(2)}`, icon: Target, up: totalPnl >= 0 },
          ].map((stat, i) => (
            <div key={i} className="bg-card border border-border rounded-lg p-4">
              <div className="flex items-center justify-between mb-1">
                <span className="text-[10px] text-muted-foreground uppercase tracking-wider">{stat.label}</span>
                <stat.icon className={cn("h-4 w-4", stat.up ? "text-emerald-500" : "text-red-500")} />
              </div>
              <div className={cn("text-lg font-bold tabular-nums", stat.up ? "text-emerald-500" : "text-red-500")}>{stat.value}</div>
            </div>
          ))}
        </div>

        {/* Search + Filter */}
        <div className="flex items-center gap-3">
          <div className="relative flex-1 max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
            <input type="text" placeholder="Search by symbol or notes..." value={searchQuery} onChange={e => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-4 py-2 bg-muted/50 border border-border rounded-lg text-xs placeholder:text-muted-foreground focus:outline-none focus:border-primary/50" />
          </div>
          {allTags.map(tag => (
            <button key={tag} onClick={() => setTagFilter(tagFilter === tag ? null : tag)}
              className={cn("px-2.5 py-1.5 text-[10px] rounded-lg border transition-colors",
                tagFilter === tag ? "bg-primary/10 border-primary/40 text-primary font-medium" : "border-border text-muted-foreground hover:text-foreground")}>
              {tag}
            </button>
          ))}
        </div>

        {/* Journal Entries Table */}
        <div className="bg-card border border-border rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-[10px] text-muted-foreground uppercase tracking-wider">
                  <th className="text-left px-4 py-3 font-medium">Date</th>
                  <th className="text-left px-4 py-3 font-medium">Symbol</th>
                  <th className="text-left px-4 py-3 font-medium">Direction</th>
                  <th className="text-right px-4 py-3 font-medium">Entry</th>
                  <th className="text-right px-4 py-3 font-medium">Exit</th>
                  <th className="text-right px-4 py-3 font-medium">Qty</th>
                  <th className="text-right px-4 py-3 font-medium">PnL</th>
                  <th className="text-left px-4 py-3 font-medium">Tags</th>
                  <th className="text-left px-4 py-3 font-medium">Notes</th>
                </tr>
              </thead>
              <tbody>
                {filteredEntries.map(entry => (
                  <tr key={entry.id} className="border-b border-border/50 hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-3 text-xs text-muted-foreground">{entry.date}</td>
                    <td className="px-4 py-3 text-xs font-semibold">{entry.symbol}</td>
                    <td className="px-4 py-3">
                      <span className={cn("text-[10px] px-1.5 py-0.5 rounded font-medium", entry.direction === "long" ? "bg-emerald-500/10 text-emerald-500" : "bg-red-500/10 text-red-500")}>{entry.direction}</span>
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-mono tabular-nums">${entry.entryPrice.toLocaleString()}</td>
                    <td className="px-4 py-3 text-right text-xs font-mono tabular-nums">${entry.exitPrice.toLocaleString()}</td>
                    <td className="px-4 py-3 text-right text-xs font-mono tabular-nums">{entry.quantity}</td>
                    <td className={cn("px-4 py-3 text-right text-xs font-mono font-bold tabular-nums", entry.pnl >= 0 ? "text-emerald-500" : "text-red-500")}>
                      {entry.pnl >= 0 ? "+" : ""}${entry.pnl.toFixed(2)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1 flex-wrap">
                        {entry.tags.map(tag => (
                          <span key={tag} className="text-[9px] px-1.5 py-0.5 rounded bg-muted/50 text-muted-foreground">{tag}</span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-muted-foreground max-w-48 truncate">{entry.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* New Entry Modal */}
      {showForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setShowForm(false)} />
          <div className="relative bg-card border border-border rounded-2xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-border">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-lg bg-primary/10 flex items-center justify-center"><Plus className="h-5 w-5 text-primary" /></div>
                <div><h2 className="text-lg font-semibold">New Journal Entry</h2><p className="text-xs text-muted-foreground">Log your trade details</p></div>
              </div>
              <button onClick={() => setShowForm(false)} className="p-1.5 rounded-md hover:bg-muted transition-colors text-muted-foreground"><X className="h-5 w-5" /></button>
            </div>
            <div className="px-6 py-5 space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-medium mb-1 block">Symbol</label>
                  <input type="text" placeholder="e.g. BTCUSD" value={form.symbol} onChange={e => setForm(f => ({ ...f, symbol: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Direction</label>
                  <div className="flex gap-2">
                    <button onClick={() => setForm(f => ({ ...f, direction: "long" }))}
                      className={cn("flex-1 py-2 rounded-lg text-xs font-medium border transition-colors", form.direction === "long" ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-500" : "border-border text-muted-foreground")}>LONG</button>
                    <button onClick={() => setForm(f => ({ ...f, direction: "short" }))}
                      className={cn("flex-1 py-2 rounded-lg text-xs font-medium border transition-colors", form.direction === "short" ? "bg-red-500/10 border-red-500/30 text-red-500" : "border-border text-muted-foreground")}>SHORT</button>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-4">
                <div>
                  <label className="text-xs font-medium mb-1 block">Entry Price</label>
                  <input type="number" placeholder="0.00" value={form.entryPrice} onChange={e => setForm(f => ({ ...f, entryPrice: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Exit Price</label>
                  <input type="number" placeholder="0.00" value={form.exitPrice} onChange={e => setForm(f => ({ ...f, exitPrice: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Quantity</label>
                  <input type="number" placeholder="0.00" value={form.quantity} onChange={e => setForm(f => ({ ...f, quantity: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-4">
                <div>
                  <label className="text-xs font-medium mb-1 block">PnL ($)</label>
                  <input type="number" placeholder="0.00" value={form.pnl} onChange={e => setForm(f => ({ ...f, pnl: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Fees ($)</label>
                  <input type="number" placeholder="0.00" value={form.fees} onChange={e => setForm(f => ({ ...f, fees: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm font-mono focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Date</label>
                  <input type="date" value={form.date} onChange={e => setForm(f => ({ ...f, date: e.target.value }))}
                    className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50" />
                </div>
              </div>
              <div>
                <label className="text-xs font-medium mb-1 block">Tags (comma separated)</label>
                <input type="text" placeholder="e.g. scalping, BTC, momentum" value={form.tags} onChange={e => setForm(f => ({ ...f, tags: e.target.value }))}
                  className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50" />
              </div>
              <div>
                <label className="text-xs font-medium mb-1 block">Notes</label>
                <textarea rows={3} placeholder="What worked? What didn't? Emotional state?" value={form.notes} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))}
                  className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-primary/50 resize-none" />
              </div>
            </div>
            <div className="px-6 py-4 border-t border-border flex items-center justify-end gap-3 bg-muted/20">
              <button onClick={() => setShowForm(false)} className="px-4 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">Cancel</button>
              <button onClick={handleSubmit} disabled={!form.symbol || !form.entryPrice || !form.exitPrice}
                className={cn("px-6 py-2 rounded-lg text-sm font-semibold flex items-center gap-2 transition-all",
                  form.symbol && form.entryPrice && form.exitPrice ? "bg-primary text-primary-foreground hover:bg-primary/90" : "bg-muted text-muted-foreground cursor-not-allowed")}>
                <Save className="h-4 w-4" /> Save Entry
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
