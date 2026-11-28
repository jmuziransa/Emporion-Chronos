"use client";

import { useCallback, useEffect, useState } from "react";
import { api, fmtNum } from "@/lib/api";
import type { CalendarEvent, MarketQuotes, NewsItem, Quote, Sentiment } from "@/lib/types";
import { EmptyState, SkeletonRows } from "./bits";
import { Activity, CalendarDays, Newspaper, TrendingDown, TrendingUp } from "lucide-react";

const IMPACT_TONE: Record<string, string> = {
  high: "text-red-400 bg-red-500/10 border-red-500/30",
  medium: "text-amber-400 bg-amber-500/10 border-amber-500/30",
  low: "text-zinc-400 bg-zinc-500/10 border-zinc-500/30",
};

function QuoteRow({ q }: { q: Quote }) {
  const up = (q.change ?? 0) >= 0;
  const digits = q.price >= 1000 ? 2 : q.price >= 10 ? 2 : 4;
  return (
    <div className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2">
      <div>
        <div className="text-sm font-medium text-zinc-200">{q.name}</div>
        <div className="text-[10px] uppercase tracking-wider text-zinc-600">{q.symbol}</div>
      </div>
      <div className="text-right">
        <div className="font-mono text-sm text-zinc-100">{fmtNum(q.price, digits)}</div>
        {q.change_pct != null && (
          <div className={`flex items-center justify-end gap-1 text-xs ${up ? "text-emerald-400" : "text-red-400"}`}>
            {up ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
            {up ? "+" : ""}{fmtNum(q.change_pct, 2)}%
          </div>
        )}
      </div>
    </div>
  );
}

function QuoteGroup({ title, quotes }: { title: string; quotes: Quote[] | undefined }) {
  return (
    <div>
      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">{title}</h4>
      <div className="space-y-1.5">
        {quotes === undefined ? (
          <SkeletonRows rows={3} />
        ) : quotes.length === 0 ? (
          <div className="rounded-lg border border-dashed border-zinc-800 px-3 py-4 text-center text-xs text-zinc-600">
            no data
          </div>
        ) : (
          quotes.map((q) => <QuoteRow key={q.symbol} q={q} />)
        )}
      </div>
    </div>
  );
}

export function MarketView() {
  const [quotes, setQuotes] = useState<MarketQuotes | null>(null);
  const [sentiments, setSentiments] = useState<Sentiment[] | null>(null);
  const [calendar, setCalendar] = useState<CalendarEvent[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);

  const loadQuotes = useCallback(async () => {
    const res = await api.get<MarketQuotes>("market/quotes");
    if (res.ok) setQuotes(res.data);
  }, []);

  useEffect(() => {
    (async () => {
      const [s, c, n] = await Promise.all([
        api.get<{ sentiments: Sentiment[] }>("market/sentiments"),
        api.get<{ events: CalendarEvent[] }>("market/calendar"),
        api.get<{ items: NewsItem[] }>("market/news"),
      ]);
      if (s.ok) setSentiments(s.data.sentiments);
      if (c.ok) setCalendar(c.data.events);
      if (n.ok) setNews(n.data.items);
    })();
    loadQuotes();
    const t = setInterval(loadQuotes, 30000);
    const t2 = setInterval(async () => {
      const s = await api.get<{ sentiments: Sentiment[] }>("market/sentiments");
      if (s.ok) setSentiments(s.data.sentiments);
    }, 5000);
    return () => {
      clearInterval(t);
      clearInterval(t2);
    };
  }, [loadQuotes]);

  const fg = quotes?.fear_greed;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">Market</h2>
          <p className="text-sm text-zinc-500">
            Live quotes (worldmonitor-backed) · sentiments from open platform positions ·
            economic calendar · news.
          </p>
        </div>
        {quotes && (
          <span className="rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-500">
            source: {quotes.source} · {new Date(quotes.as_of).toLocaleTimeString()}
          </span>
        )}
      </div>

      {/* fear & greed + quote boards */}
      <div className="grid gap-6 lg:grid-cols-4">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 lg:col-span-1">
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            Fear &amp; Greed
          </h3>
          {quotes === null ? (
            <SkeletonRows rows={2} />
          ) : fg ? (
            <div className="text-center">
              <div
                className={`mx-auto flex h-24 w-24 items-center justify-center rounded-full border-8 text-2xl font-bold ${
                  fg.value >= 60
                    ? "border-emerald-500/40 text-emerald-400"
                    : fg.value >= 40
                      ? "border-amber-500/40 text-amber-400"
                      : "border-red-500/40 text-red-400"
                }`}
              >
                {fg.value}
              </div>
              <div className="mt-3 text-sm font-medium text-zinc-200">{fg.label}</div>
              <div className="text-xs text-zinc-600">via {fg.source}</div>
            </div>
          ) : (
            <div className="text-center text-xs text-zinc-600">unavailable</div>
          )}
          <div className="mt-4 space-y-1 border-t border-zinc-800 pt-3 text-xs text-zinc-500">
            <div className="flex justify-between"><span>Indices</span><span className="text-zinc-300">{quotes?.indices.length ?? 0}</span></div>
            <div className="flex justify-between"><span>Commodities</span><span className="text-zinc-300">{quotes?.commodities.length ?? 0}</span></div>
            <div className="flex justify-between"><span>FX</span><span className="text-zinc-300">{quotes?.fx.length ?? 0}</span></div>
            <div className="flex justify-between"><span>Crypto</span><span className="text-zinc-300">{quotes?.crypto.length ?? 0}</span></div>
          </div>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 lg:col-span-3">
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
            <QuoteGroup title="Indices" quotes={quotes?.indices} />
            <QuoteGroup title="Commodities" quotes={quotes?.commodities} />
            <QuoteGroup title="Forex" quotes={quotes?.fx} />
            <QuoteGroup title="Crypto" quotes={quotes?.crypto} />
          </div>
        </div>
      </div>

      {/* sentiments + calendar + news */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
          <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <Activity className="h-4 w-4 text-amber-400" /> Trader Sentiments
          </h3>
          {sentiments === null ? (
            <SkeletonRows rows={4} />
          ) : sentiments.length === 0 ? (
            <EmptyState title="No open positions on the platform yet" hint="Sentiment builds from live aggregate positions" />
          ) : (
            <div className="space-y-4">
              {sentiments.map((s) => (
                <div key={s.symbol}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-zinc-300">{s.symbol}</span>
                    <span className="text-zinc-500">
                      {fmtNum(s.long_pct, 0)}% long · {fmtNum(s.short_pct, 0)}% short
                    </span>
                  </div>
                  <div className="flex h-2 overflow-hidden rounded-full bg-zinc-800">
                    <div className="bg-emerald-500/80" style={{ width: `${s.long_pct}%` }} />
                    <div className="bg-red-500/80" style={{ width: `${s.short_pct}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
          <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <CalendarDays className="h-4 w-4 text-amber-400" /> Economic Calendar
          </h3>
          <div className="max-h-72 space-y-2 overflow-y-auto">
            {calendar.slice(0, 12).map((e, i) => (
              <div key={i} className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm">
                <div>
                  <div className="text-zinc-200">{e.event}</div>
                  <div className="text-xs text-zinc-500">{e.date} {e.time || ""} · {e.currency}</div>
                </div>
                <span className={`rounded border px-2 py-0.5 text-xs ${IMPACT_TONE[e.impact] || IMPACT_TONE.low}`}>
                  {e.impact}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
          <Newspaper className="h-4 w-4 text-amber-400" /> News
        </h3>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {news.slice(0, 9).map((n, i) => (
            <div key={i} className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <div className="mb-1 flex items-center gap-2 text-xs">
                <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-amber-300">{n.tag}</span>
                <span className="text-zinc-600">{n.source}</span>
              </div>
              <div className="text-sm font-medium text-zinc-200">{n.title}</div>
              <p className="mt-1 line-clamp-2 text-xs text-zinc-500">{n.summary}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
