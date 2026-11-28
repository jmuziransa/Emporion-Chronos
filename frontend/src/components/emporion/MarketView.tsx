"use client";

import { useEffect, useState } from "react";
import { api, fmtNum } from "@/lib/api";
import type { CalendarEvent, NewsItem, Sentiment } from "@/lib/types";
import { EmptyState, SkeletonRows } from "./bits";
import { Activity, CalendarDays, Newspaper } from "lucide-react";

const IMPACT_TONE: Record<string, string> = {
  high: "text-red-400 bg-red-500/10 border-red-500/30",
  medium: "text-amber-400 bg-amber-500/10 border-amber-500/30",
  low: "text-zinc-400 bg-zinc-500/10 border-zinc-500/30",
};

export function MarketView() {
  const [sentiments, setSentiments] = useState<Sentiment[] | null>(null);
  const [calendar, setCalendar] = useState<CalendarEvent[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);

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
    const t = setInterval(async () => {
      const s = await api.get<{ sentiments: Sentiment[] }>("market/sentiments");
      if (s.ok) setSentiments(s.data.sentiments);
    }, 5000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-zinc-100">Market Tools</h2>
        <p className="text-sm text-zinc-500">
          Live sentiments from open platform positions · economic calendar · news.
        </p>
      </div>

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
                    <span className="font-semibold text-zinc-200">{s.symbol}</span>
                    <span className="font-mono text-zinc-500">
                      <span className="text-emerald-400">{s.long_pct}%</span>
                      {" / "}
                      <span className="text-red-400">{s.short_pct}%</span>
                    </span>
                  </div>
                  <div className="flex h-2.5 overflow-hidden rounded-full bg-zinc-800">
                    <div className="bg-emerald-500" style={{ width: `${s.long_pct}%` }} />
                    <div className="bg-red-500" style={{ width: `${s.short_pct}%` }} />
                  </div>
                  <div className="mt-1 flex justify-between font-mono text-[10px] text-zinc-600">
                    <span>long {fmtNum(s.long_volume)}</span>
                    <span>short {fmtNum(s.short_volume)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-6">
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
            <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
              <CalendarDays className="h-4 w-4 text-amber-400" /> Economic Calendar
              <span className="ml-auto rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] font-normal text-zinc-400">seed data</span>
            </h3>
            <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
              {calendar.map((e, i) => (
                <div key={i} className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-950/50 px-3 py-2">
                  <div className="w-16 shrink-0 font-mono text-xs text-zinc-500">
                    {e.date || e.day}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm text-zinc-200">{e.event}</div>
                    <div className="text-[10px] text-zinc-600">{e.currency} {e.time ? `· ${e.time} UTC` : ""}</div>
                  </div>
                  <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${IMPACT_TONE[e.impact] || IMPACT_TONE.low}`}>
                    {e.impact}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
            <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
              <Newspaper className="h-4 w-4 text-amber-400" /> Market News
              <span className="ml-auto rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] font-normal text-zinc-400">sample feed</span>
            </h3>
            <div className="space-y-2">
              {news.map((n, i) => (
                <div key={i} className="rounded-lg border border-zinc-800 bg-zinc-950/50 px-3 py-2.5">
                  <div className="text-sm font-medium text-zinc-200">{n.title}</div>
                  <div className="mt-0.5 text-xs leading-relaxed text-zinc-500">{n.summary}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
