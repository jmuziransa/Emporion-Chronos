"use client";

/**
 * The watchlist (Plan §35.3) — the registry's instruments with live
 * quotes from the rings. A symbol with no tick says stale; the list never
 * invents a price (§50.5: staleness is a state, not a default).
 */

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

const WATCH_KEY = "emporion.watchlist";

export default function Watchlist({
  selected,
  onSelect,
}: {
  selected: string;
  onSelect: (symbol: string) => void;
}) {
  const [watch, setWatch] = useState<string[]>([]);
  const [quotes, setQuotes] = useState<Record<string, any>>({});
  const [instruments, setInstruments] = useState<any[]>([]);
  const [adding, setAdding] = useState("");

  useEffect(() => {
    try {
      const saved = JSON.parse(window.localStorage.getItem(WATCH_KEY) ?? "[]");
      if (Array.isArray(saved) && saved.length) {
        setWatch(saved);
        return;
      }
    } catch { /* fall through to the default */ }
    api.get("/api/market/instruments").then((rows) => {
      const syms = rows.slice(0, 6).map((r: any) => r.symbol);
      setWatch(syms);
      setInstruments(rows);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (!watch.length) return;
    const load = useCallback(async () => {
      try {
        const rows = await api.get(
          `/api/market/quotes?symbols=${encodeURIComponent(watch.join(","))}`);
        setQuotes(Object.fromEntries(rows.map((r: any) => [r.symbol, r])));
      } catch { /* the next poll brings it back */ }
    }, [watch]);
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [watch]);

  function persist(next: string[]) {
    setWatch(next);
    window.localStorage.setItem(WATCH_KEY, JSON.stringify(next));
  }

  function add() {
    const sym = adding.trim().toUpperCase();
    if (!sym || watch.includes(sym)) return;
    persist([...watch, sym]);
    setAdding("");
  }

  function remove(sym: string) {
    persist(watch.filter((s) => s !== sym));
    if (selected === sym && watch.length > 1) {
      onSelect(watch.find((s) => s !== sym)!);
    }
  }

  return (
    <div>
      {watch.map((sym) => {
        const q = quotes[sym];
        const spread = q && q.bid != null && q.ask != null ? q.ask - q.bid : null;
        return (
          <div key={sym}
               className={`watch-item ${sym === selected ? "selected" : ""}`}
               onClick={() => onSelect(sym)}
               title={q?.stale ? "no tick yet — the symbol has no live price" : `${sym}`}>
            <span className="sym">{sym}</span>
            {q?.stale ? (
              <span className="stale">—</span>
            ) : (
              <span className="mono" style={{ fontSize: 11, display: "flex", gap: 6 }}>
                <span className="down">{q.bid != null ? q.bid.toFixed(5) : "—"}</span>
                <span className="up">{q.ask != null ? q.ask.toFixed(5) : "—"}</span>
                <span className="faint">{spread != null ? spread.toFixed(5) : "—"}</span>
              </span>
            )}
            <span className="faint" style={{ cursor: "pointer", padding: "0 2px" }}
                  onClick={(e) => { e.stopPropagation(); remove(sym); }}>×</span>
          </div>
        );
      })}
      {!watch.length && <div className="empty">the watchlist is empty</div>}
      <div className="faint" style={{ marginTop: 6, fontSize: 10 }}>
        bid / ask / spread — live from the rings; a symbol with no tick says stale
      </div>
      <div style={{ display: "flex", gap: 6, marginTop: 8 }}>
        <input placeholder="add symbol…" value={adding}
               onChange={(e) => setAdding(e.target.value)}
               onKeyDown={(e) => e.key === "Enter" && add()} />
        <button onClick={add}>Add</button>
      </div>
      {!!instruments.length && (
        <div className="faint" style={{ marginTop: 8, fontSize: 11 }}>
          {instruments.length} instrument{instruments.length === 1 ? "" : "s"} in the registry
        </div>
      )}
    </div>
  );
}
