"use client";

/**
 * The watchlist (Plan §35.3, after the TradeLocker references) — the
 * registry's instruments with live quotes from the rings, a search box,
 * a favorites star and an All / Favorites filter. A symbol with no tick
 * says stale; the list never invents a price (§50.5: staleness is a
 * state, not a default).
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";

const WATCH_KEY = "emporion.watchlist";
const FAV_KEY = "emporion.favorites";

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
  const [search, setSearch] = useState("");
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  const [favorites, setFavorites] = useState<string[]>([]);

  useEffect(() => {
    try {
      const saved = JSON.parse(window.localStorage.getItem(WATCH_KEY) ?? "[]");
      if (Array.isArray(saved) && saved.length) setWatch(saved);
    } catch { /* fall through to the default */ }
    try {
      const favs = JSON.parse(window.localStorage.getItem(FAV_KEY) ?? "[]");
      if (Array.isArray(favs)) setFavorites(favs);
    } catch { /* no favorites yet */ }
    api.get("/api/market/instruments").then((rows) => {
      if (!watch.length) {
        setWatch(rows.slice(0, 6).map((r: any) => r.symbol));
      }
      setInstruments(rows);
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // `useCallback` inside the effect below was an **invalid hook call**: it
  // threw the moment the list had a symbol in it, which took the whole trade
  // screen down (a blank page, indistinguishable from being logged out). The
  // poller is a hook of this component, so it is declared here.
  const loadQuotes = useCallback(async () => {
    if (!watch.length) return;
    try {
      const rows = await api.get(
        `/api/market/quotes?symbols=${encodeURIComponent(watch.join(","))}`);
      setQuotes(Object.fromEntries(rows.map((r: any) => [r.symbol, r])));
    } catch { /* the next poll brings it back */ }
  }, [watch]);

  useEffect(() => {
    if (!watch.length) return;
    loadQuotes();
    const t = setInterval(loadQuotes, 3000);
    return () => clearInterval(t);
  }, [loadQuotes, watch.length]);

  function persist(next: string[]) {
    setWatch(next);
    window.localStorage.setItem(WATCH_KEY, JSON.stringify(next));
  }

  function toggleFavorite(sym: string) {
    setFavorites((favs) => {
      const next = favs.includes(sym)
        ? favs.filter((s) => s !== sym)
        : [...favs, sym];
      window.localStorage.setItem(FAV_KEY, JSON.stringify(next));
      return next;
    });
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

  const shown = useMemo(() => {
    let rows = watch;
    if (onlyFavorites) rows = rows.filter((s) => favorites.includes(s));
    if (search.trim()) {
      const q = search.trim().toUpperCase();
      rows = rows.filter((s) => s.includes(q));
    }
    return rows;
  }, [watch, favorites, onlyFavorites, search]);

  return (
    <div>
      {/* the references' watchlist header: search, the filter, favorites */}
      <div style={{ display: "flex", gap: 4, marginBottom: 6 }}>
        <input placeholder="Search…" value={search}
               onChange={(e) => setSearch(e.target.value)}
               style={{ flex: 1 }} />
        <button className={onlyFavorites ? "active" : ""}
                title={onlyFavorites ? "all instruments" : "favorites only"}
                onClick={() => setOnlyFavorites(!onlyFavorites)}>★</button>
      </div>

      {shown.map((sym) => {
        // A symbol with no quote yet is *absent*, not a zero — and `q?.stale`
        // is undefined for it, which used to fall through to `q.bid` and throw
        // out of the whole screen (the terminal blanked instead of showing one
        // symbol without a price).
        const q = quotes[sym];
        const priced = Boolean(q) && !q.stale;
        const spread = priced && q.bid != null && q.ask != null ? q.ask - q.bid : null;
        return (
          <div key={sym}
               className={`watch-item ${sym === selected ? "selected" : ""}`}
               onClick={() => onSelect(sym)}
               title={priced ? `${sym}` : "no tick yet — the symbol has no live price"}>
            <span className="sym">{sym}</span>
            {!priced ? (
              <span className="stale">—</span>
            ) : (() => {
              // market convention digits: indices/metals · JPY-class · forex
              const a = q.bid != null ? Math.abs(q.bid) : 0;
              const d = a >= 500 ? 2 : a >= 20 ? 3 : 5;
              return (
                <span className="mono" style={{ fontSize: 11, display: "flex", gap: 6 }}>
                  <span className="down">{q.bid != null ? q.bid.toFixed(d) : "—"}</span>
                  <span className="up">{q.ask != null ? q.ask.toFixed(d) : "—"}</span>
                  <span className="faint">{spread != null ? spread.toFixed(d) : "—"}</span>
                </span>
              );
            })()}
            <span title="favorite"
                  style={{ cursor: "pointer", padding: "0 2px",
                           color: favorites.includes(sym) ? "var(--warn)" : "var(--text-faint)" }}
                  onClick={(e) => { e.stopPropagation(); toggleFavorite(sym); }}>★</span>
            <span className="faint" style={{ cursor: "pointer", padding: "0 2px" }}
                  onClick={(e) => { e.stopPropagation(); remove(sym); }}>×</span>
          </div>
        );
      })}
      {!shown.length && (
        <div className="empty">
          {search.trim() ? "no symbol matches" : onlyFavorites
            ? "no favorites yet — star a symbol" : "the watchlist is empty"}
        </div>
      )}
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
