"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, fmtNum, fmtTime } from "@/lib/api";
import type { CalendarEvent, MarketQuotes, NewsItem, Quote, Sentiment } from "@/lib/types";
import { EmptyState, SkeletonRows } from "./bits";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  Activity,
  CalendarDays,
  Gauge,
  LineChart,
  Newspaper,
  TrendingDown,
  TrendingUp,
} from "lucide-react";

const IMPACT_TONE: Record<string, string> = {
  high: "text-down bg-down-soft border-down/30",
  medium: "text-warn bg-warn-soft border-warn/30",
  low: "text-muted-foreground bg-zinc-500/10 border-zinc-500/30",
};

// ---------------------------------------------------------------- sentiment engine types

interface SentimentNewsItem {
  title: string;
  sentiment: number;
  source?: string;
  ts?: string;
}

type AssetSentimentValue = number | { score?: number; value?: number; label?: string };

interface SentimentOverview {
  fear_greed: {
    score: number;
    label: string;
    components?: Record<string, number> | null;
    source?: string;
  } | null;
  news?: SentimentNewsItem[] | null;
  assets?: Record<string, AssetSentimentValue> | null;
}

interface SentimentHistoryRow {
  ts: string;
  asset: string;
  score: number;
  source?: string;
}

type SentimentHistoryResponse = SentimentHistoryRow[] | { rows?: SentimentHistoryRow[] };

/** The v3 sentiment engine may be mounted under /api/v1 or /v1 during rollout — try both. */
const SENTIMENT_PATHS = ["api/v1/market/sentiment", "v1/market/sentiment", "market/sentiment"];
const SENTIMENT_HISTORY_PATHS = [
  "api/v1/market/sentiment/history?limit=50",
  "v1/market/sentiment/history?limit=50",
  "market/sentiment/history?limit=50",
];

async function getFirstOk<T>(paths: string[]): Promise<{ ok: boolean; data: T | null }> {
  for (const path of paths) {
    try {
      const res = await api.get<T>(path);
      if (res.ok && res.data) return { ok: true, data: res.data };
    } catch {
      // network hiccup — try the next candidate path
    }
  }
  return { ok: false, data: null };
}

// ---------------------------------------------------------------- fear & greed bands

const ZONES = [
  { from: 0, to: 24, label: "Extreme Fear", color: "#ef4444", text: "text-down" },
  { from: 25, to: 44, label: "Fear", color: "#f97316", text: "text-orange-400" },
  { from: 45, to: 55, label: "Neutral", color: "#fbbf24", text: "text-warn" },
  { from: 56, to: 75, label: "Greed", color: "#84cc16", text: "text-lime-500" },
  { from: 76, to: 100, label: "Extreme Greed", color: "#10b981", text: "text-up" },
] as const;

function bandOf(score: number) {
  const s = Math.min(100, Math.max(0, score));
  return ZONES.find((z) => s <= z.to) ?? ZONES[ZONES.length - 1];
}

/** Components/assets may arrive on a 0-100 or -1..1 scale — normalise to 0-100. */
function to100(v: number): number {
  return Math.abs(v) <= 1 ? v * 100 : v;
}

function prettifyKey(key: string): string {
  return key
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .trim();
}

// ---------------------------------------------------------------- gauge

function FearGreedGauge({ score, label }: { score: number; label: string }) {
  const cx = 110;
  const cy = 100;
  const r = 80;
  const clamped = Math.min(100, Math.max(0, score));
  const angleFor = (v: number) => 180 - v * 1.8;
  const pointAt = (deg: number, radius: number) => {
    const rad = (deg * Math.PI) / 180;
    return { x: cx + radius * Math.cos(rad), y: cy - radius * Math.sin(rad) };
  };
  const arcPath = (from: number, to: number) => {
    const p1 = pointAt(angleFor(from), r);
    const p2 = pointAt(angleFor(to), r);
    return `M ${p1.x.toFixed(2)} ${p1.y.toFixed(2)} A ${r} ${r} 0 0 1 ${p2.x.toFixed(2)} ${p2.y.toFixed(2)}`;
  };
  const band = bandOf(clamped);
  const needle = pointAt(angleFor(clamped), r - 18);

  return (
    <svg
      viewBox="0 0 220 150"
      className="w-full max-w-[300px]"
      role="img"
      aria-label={`Fear and Greed index ${Math.round(clamped)} of 100 — ${label}`}
    >
      {ZONES.map((z) => (
        <path
          key={z.label}
          d={arcPath(z.from, z.to)}
          stroke={z.color}
          strokeWidth={12}
          fill="none"
          strokeLinecap="butt"
        />
      ))}
      <line
        x1={cx}
        y1={cy}
        x2={needle.x}
        y2={needle.y}
        stroke="#e4e4e7"
        strokeWidth={3}
        strokeLinecap="round"
      />
      <circle cx={cx} cy={cy} r={5} fill="#e4e4e7" />
      <text x={30} y={122} textAnchor="middle" fontSize={10} fill="#71717a">
        0
      </text>
      <text x={190} y={122} textAnchor="middle" fontSize={10} fill="#71717a">
        100
      </text>
      <text x={cx} y={134} textAnchor="middle" fontSize={30} fontWeight={700} fill={band.color}>
        {Math.round(clamped)}
      </text>
    </svg>
  );
}

// ---------------------------------------------------------------- small pieces

function SentimentPill({ v }: { v: number }) {
  const positive = v > 0.05;
  const negative = v < -0.05;
  const cls = positive
    ? "bg-up-soft text-up"
    : negative
      ? "bg-down-soft text-down"
      : "bg-zinc-500/10 text-muted-foreground";
  const mark = positive ? "▲" : negative ? "▼" : "•";
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 font-mono text-xs font-medium tabular-nums ${cls}`}
      title={positive ? "positive" : negative ? "negative" : "neutral"}
    >
      <span aria-hidden="true">{mark}</span>
      {v > 0 ? "+" : ""}
      {v.toFixed(2)}
    </span>
  );
}

function normalizeAssets(
  assets: Record<string, AssetSentimentValue> | null | undefined
): Array<{ key: string; score: number; label: string }> {
  if (!assets) return [];
  const out: Array<{ key: string; score: number; label: string }> = [];
  for (const [key, value] of Object.entries(assets)) {
    let raw: number | null = null;
    let label: string | undefined;
    if (typeof value === "number") {
      raw = value;
    } else if (value && typeof value === "object") {
      if (typeof value.score === "number") raw = value.score;
      else if (typeof value.value === "number") raw = value.value;
      if (typeof value.label === "string") label = value.label;
    }
    if (raw == null || !Number.isFinite(raw)) continue;
    const score = to100(raw);
    out.push({ key, score, label: label ?? bandOf(score).label });
  }
  return out.sort((a, b) => b.score - a.score);
}

function AssetChips({ assets }: { assets: Array<{ key: string; score: number; label: string }> }) {
  return (
    <div className="flex flex-wrap gap-2">
      {assets.map((a) => {
        const band = bandOf(a.score);
        return (
          <span
            key={a.key}
            className="inline-flex items-center gap-2 rounded-full border border-border bg-background px-3 py-1 text-xs transition hover:border-input"
          >
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: band.color }} aria-hidden="true" />
            <span className="font-semibold text-foreground/90">{a.key}</span>
            <span className="font-mono text-muted-foreground">{fmtNum(a.score, 0)}</span>
            <span className="text-muted-foreground/60">{a.label}</span>
          </span>
        );
      })}
    </div>
  );
}

function ComponentCards({ components }: { components: Record<string, number> }) {
  const entries = Object.entries(components).filter(
    ([, v]) => typeof v === "number" && Number.isFinite(v)
  );
  if (entries.length === 0) return null;
  return (
    <section aria-label="Fear and Greed index components">
      <h3 className="mb-3 text-sm font-semibold text-foreground/90">Index Components</h3>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {entries.map(([key, v]) => {
          const pct = Math.min(100, Math.max(0, to100(v)));
          const band = bandOf(pct);
          return (
            <div
              key={key}
              className="rounded-lg border border-border bg-background px-3 py-2.5 transition hover:border-input"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-xs font-medium text-foreground/80" title={prettifyKey(key)}>
                  {prettifyKey(key)}
                </span>
                <span className={`font-mono text-xs font-semibold tabular-nums ${band.text}`}>
                  {fmtNum(pct, 0)}
                </span>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-accent">
                <div
                  className="h-full rounded-full"
                  style={{ width: `${pct}%`, backgroundColor: band.color }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- quotes (existing)

function QuoteRow({ q }: { q: Quote }) {
  const up = (q.change ?? 0) >= 0;
  const digits = q.price >= 1000 ? 2 : q.price >= 10 ? 2 : 4;
  return (
    <div className="flex items-center justify-between rounded-lg border border-border bg-background px-3 py-2 transition hover:border-input">
      <div>
        <div className="text-sm font-medium text-foreground/90">{q.name}</div>
        <div className="text-[10px] uppercase tracking-wider text-muted-foreground/60">{q.symbol}</div>
      </div>
      <div className="text-right">
        <div className="font-mono text-sm text-foreground">{fmtNum(q.price, digits)}</div>
        {q.change_pct != null && (
          <div
            className={`flex items-center justify-end gap-1 text-xs ${up ? "text-up" : "text-down"}`}
          >
            {up ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
            {up ? "+" : ""}
            {fmtNum(q.change_pct, 2)}%
          </div>
        )}
      </div>
    </div>
  );
}

function QuoteGroup({ title, quotes }: { title: string; quotes: Quote[] | undefined }) {
  return (
    <div>
      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">{title}</h4>
      <div className="space-y-1.5">
        {quotes === undefined ? (
          <SkeletonRows rows={3} />
        ) : quotes.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border px-3 py-4 text-center text-xs text-muted-foreground/60">
            no data
          </div>
        ) : (
          quotes.map((q) => <QuoteRow key={q.symbol} q={q} />)
        )}
      </div>
    </div>
  );
}

function TraderSentimentsCard({ sentiments }: { sentiments: Sentiment[] | null }) {
  return (
    <div className="rounded-xl border border-border bg-card/60 p-5">
      <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
        <Activity className="h-4 w-4 text-warn" aria-hidden="true" /> Trader Sentiments
      </h3>
      {sentiments === null ? (
        <SkeletonRows rows={4} />
      ) : sentiments.length === 0 ? (
        <EmptyState
          title="No open positions on the platform yet"
          hint="Sentiment builds from live aggregate positions"
        />
      ) : (
        <div className="space-y-4">
          {sentiments.map((s) => (
            <div key={s.symbol}>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="font-medium text-foreground/80">{s.symbol}</span>
                <span className="text-muted-foreground">
                  {fmtNum(s.long_pct, 0)}% long · {fmtNum(s.short_pct, 0)}% short
                </span>
              </div>
              <div className="flex h-2 overflow-hidden rounded-full bg-accent" aria-hidden="true">
                <div className="bg-emerald-500/80" style={{ width: `${s.long_pct}%` }} />
                <div className="bg-red-500/80" style={{ width: `${s.short_pct}%` }} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- main view

export function MarketView() {
  const [quotes, setQuotes] = useState<MarketQuotes | null>(null);
  const [sentiments, setSentiments] = useState<Sentiment[] | null>(null);
  const [calendar, setCalendar] = useState<CalendarEvent[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);

  // v3 sentiment engine (fear & greed + news tone + per-asset scores + history)
  const [sent, setSent] = useState<SentimentOverview | null>(null);
  const [sentStatus, setSentStatus] = useState<"loading" | "ready" | "unavailable">("loading");
  const [history, setHistory] = useState<SentimentHistoryRow[]>([]);

  const loadQuotes = useCallback(async () => {
    const res = await api.get<MarketQuotes>("market/quotes");
    if (res.ok) setQuotes(res.data);
  }, []);

  const loadSentiment = useCallback(async () => {
    const [ov, hist] = await Promise.all([
      getFirstOk<SentimentOverview>(SENTIMENT_PATHS),
      getFirstOk<SentimentHistoryResponse>(SENTIMENT_HISTORY_PATHS),
    ]);
    if (ov.ok && ov.data) {
      setSent(ov.data);
      setSentStatus("ready");
    } else {
      // keep last good snapshot once loaded; only flag "warming up" before that
      setSentStatus((prev) => (prev === "ready" ? "ready" : "unavailable"));
    }
    if (hist.ok && hist.data) {
      const rows = Array.isArray(hist.data) ? hist.data : hist.data.rows ?? [];
      setHistory(
        rows.filter(
          (r): r is SentimentHistoryRow =>
            !!r && typeof r.ts === "string" && typeof r.score === "number"
        )
      );
    }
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
    const initial = setTimeout(loadQuotes, 0); // deferred fetch-on-mount
    const t = setInterval(loadQuotes, 30000);
    const t2 = setInterval(async () => {
      const s = await api.get<{ sentiments: Sentiment[] }>("market/sentiments");
      if (s.ok) setSentiments(s.data.sentiments);
    }, 5000);
    return () => {
      clearTimeout(initial);
      clearInterval(t);
      clearInterval(t2);
    };
  }, [loadQuotes]);

  useEffect(() => {
    const initial = setTimeout(loadSentiment, 0); // deferred fetch-on-mount
    const t3 = setInterval(loadSentiment, 60000);
    return () => {
      clearTimeout(initial);
      clearInterval(t3);
    };
  }, [loadSentiment]);

  const fgEngine = sent?.fear_greed ?? null;
  const hasGauge = !!fgEngine && typeof fgEngine.score === "number" && Number.isFinite(fgEngine.score);
  const components =
    fgEngine && fgEngine.components && typeof fgEngine.components === "object"
      ? fgEngine.components
      : null;
  const assetChips = useMemo(() => normalizeAssets(sent?.assets), [sent]);
  const newsSentiment = useMemo(() => {
    const items = (sent?.news ?? []).filter(
      (n): n is SentimentNewsItem => !!n && typeof n.title === "string" && typeof n.sentiment === "number"
    );
    return items.sort((a, b) => Math.abs(b.sentiment) - Math.abs(a.sentiment)).slice(0, 10);
  }, [sent]);

  const historyChart = useMemo(() => {
    const byAsset = new Map<string, SentimentHistoryRow[]>();
    for (const row of history) {
      const key = (row.asset || "overall").toLowerCase();
      const arr = byAsset.get(key);
      if (arr) arr.push(row);
      else byAsset.set(key, [row]);
    }
    const preferredKey = ["overall", "combined", "market", "aggregate", "index", "all"].find((k) =>
      byAsset.has(k)
    );
    let rows = preferredKey ? byAsset.get(preferredKey) : undefined;
    let assetLabel = preferredKey ?? "";
    if (!rows) {
      const richest = [...byAsset.values()].sort((a, b) => b.length - a.length)[0];
      rows = richest ?? [];
      assetLabel = rows[0]?.asset ?? "";
    }
    const points = rows
      .slice()
      .sort((a, b) => new Date(a.ts).getTime() - new Date(b.ts).getTime())
      .map((r) => {
        const d = new Date(r.ts);
        const t = Number.isNaN(d.getTime())
          ? r.ts
          : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        return { t, score: Math.round(to100(r.score) * 10) / 10 };
      });
    return { points, assetLabel };
  }, [history]);

  const fg = quotes?.fear_greed;
  const triggerCls = "data-[state=active]:bg-warn-soft data-[state=active]:text-warn";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Market</h2>
          <p className="text-sm text-muted-foreground">
            Live quotes (worldmonitor-backed) · sentiment engine (fear &amp; greed, news tone,
            per-asset scores) · trader sentiments from open positions · economic calendar · news.
          </p>
        </div>
        {quotes && (
          <span className="rounded-md border border-border bg-card px-2 py-1 text-xs text-muted-foreground">
            source: {quotes.source} · {new Date(quotes.as_of).toLocaleTimeString()}
          </span>
        )}
      </div>

      <Tabs defaultValue="markets" className="gap-6">
        <TabsList className="bg-card" aria-label="Market view sections">
          <TabsTrigger value="markets" className={triggerCls}>
            <LineChart className="h-4 w-4" aria-hidden="true" /> Markets
          </TabsTrigger>
          <TabsTrigger value="sentiment" className={triggerCls}>
            <Gauge className="h-4 w-4" aria-hidden="true" /> Sentiment
          </TabsTrigger>
          <TabsTrigger value="events" className={triggerCls}>
            <CalendarDays className="h-4 w-4" aria-hidden="true" /> Events
          </TabsTrigger>
        </TabsList>

        {/* ------------------------------------------------ Markets */}
        <TabsContent value="markets" className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-4">
            <div className="rounded-xl border border-border bg-card/60 p-5 lg:col-span-1">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Fear &amp; Greed
              </h3>
              {quotes === null ? (
                <SkeletonRows rows={2} />
              ) : fg ? (
                <div className="text-center">
                  <div
                    className={`mx-auto flex h-24 w-24 items-center justify-center rounded-full border-8 text-2xl font-bold ${
                      fg.value >= 60
                        ? "border-emerald-500/40 text-up"
                        : fg.value >= 40
                          ? "border-amber-500/40 text-warn"
                          : "border-red-500/40 text-down"
                    }`}
                  >
                    {fg.value}
                  </div>
                  <div className="mt-3 text-sm font-medium text-foreground/90">{fg.label}</div>
                  <div className="text-xs text-muted-foreground/60">via {fg.source}</div>
                </div>
              ) : (
                <div className="text-center text-xs text-muted-foreground/60">unavailable</div>
              )}
              <div className="mt-4 space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
                <div className="flex justify-between">
                  <span>Indices</span>
                  <span className="text-foreground/80">{quotes?.indices.length ?? 0}</span>
                </div>
                <div className="flex justify-between">
                  <span>Commodities</span>
                  <span className="text-foreground/80">{quotes?.commodities.length ?? 0}</span>
                </div>
                <div className="flex justify-between">
                  <span>FX</span>
                  <span className="text-foreground/80">{quotes?.fx.length ?? 0}</span>
                </div>
                <div className="flex justify-between">
                  <span>Crypto</span>
                  <span className="text-foreground/80">{quotes?.crypto.length ?? 0}</span>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-border bg-card/60 p-5 lg:col-span-3">
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
                <QuoteGroup title="Indices" quotes={quotes?.indices} />
                <QuoteGroup title="Commodities" quotes={quotes?.commodities} />
                <QuoteGroup title="Forex" quotes={quotes?.fx} />
                <QuoteGroup title="Crypto" quotes={quotes?.crypto} />
              </div>
            </div>
          </div>
        </TabsContent>

        {/* ------------------------------------------------ Sentiment */}
        <TabsContent value="sentiment" className="space-y-6">
          {sentStatus === "loading" ? (
            <div className="grid gap-6 lg:grid-cols-3">
              <div className="rounded-xl border border-border bg-card/60 p-5">
                <SkeletonRows rows={5} />
              </div>
              <div className="rounded-xl border border-border bg-card/60 p-5 lg:col-span-2">
                <SkeletonRows rows={5} />
              </div>
            </div>
          ) : sentStatus === "unavailable" ? (
            <EmptyState
              title="Sentiment engine warming up…"
              hint="Fear & greed, news tone scoring and per-asset sentiment appear here as soon as the engine is ready."
            />
          ) : (
            <>
              <div className="grid gap-6 lg:grid-cols-3">
                {/* gauge */}
                <div className="rounded-xl border border-border bg-card/60 p-5">
                  <h3 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <Gauge className="h-4 w-4 text-warn" aria-hidden="true" /> Fear &amp;
                    Greed Index
                  </h3>
                  {hasGauge && fgEngine ? (
                    <div className="flex flex-col items-center">
                      <FearGreedGauge score={fgEngine.score} label={fgEngine.label} />
                      <div className="mt-2 text-sm font-semibold text-foreground">
                        {fgEngine.label}
                      </div>
                      {fgEngine.source && (
                        <div className="text-xs text-muted-foreground/60">via {fgEngine.source}</div>
                      )}
                      <div className="mt-4 flex w-full flex-wrap justify-center gap-x-3 gap-y-1.5">
                        {ZONES.map((z) => (
                          <span
                            key={z.label}
                            className="inline-flex items-center gap-1.5 text-[10px] text-muted-foreground"
                          >
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: z.color }}
                              aria-hidden="true"
                            />
                            {z.label}{" "}
                            <span className="text-muted-foreground/60">
                              {z.from}–{z.to}
                            </span>
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <EmptyState title="Fear & Greed unavailable" hint="No index computed yet" />
                  )}
                </div>

                {/* history sparkline + asset chips */}
                <div className="rounded-xl border border-border bg-card/60 p-5 lg:col-span-2">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      Sentiment History
                    </h3>
                    {historyChart.points.length >= 2 && (
                      <span className="text-[10px] uppercase tracking-wider text-muted-foreground/60">
                        {historyChart.assetLabel ? `${historyChart.assetLabel} · ` : ""}
                        {historyChart.points.length} readings
                      </span>
                    )}
                  </div>
                  {historyChart.points.length >= 2 ? (
                    <div className="h-44">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={historyChart.points}>
                          <defs>
                            <linearGradient id="sentFill" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor="#f59e0b" stopOpacity={0.35} />
                              <stop offset="100%" stopColor="#f59e0b" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid stroke="#2d2921" strokeDasharray="3 3" />
                          <XAxis dataKey="t" stroke="#867d68" fontSize={10} tickLine={false} />
                          <YAxis
                            stroke="#867d68"
                            fontSize={10}
                            tickLine={false}
                            domain={[0, 100]}
                            ticks={[0, 25, 50, 75, 100]}
                            width={36}
                          />
                          <Tooltip
                            contentStyle={{
                              background: "#221f19",
                              border: "1px solid #443d2e",
                              borderRadius: 8,
                              fontSize: 12,
                            }}
                            labelStyle={{ color: "#b3ab99" }}
                          />
                          <Area
                            type="monotone"
                            dataKey="score"
                            name="Score"
                            stroke="#f59e0b"
                            strokeWidth={2}
                            fill="url(#sentFill)"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <EmptyState
                      title="Not enough history yet"
                      hint="The sparkline builds as the sentiment engine records scores"
                    />
                  )}
                  {assetChips.length > 0 && (
                    <div className="mt-4 border-t border-border pt-4">
                      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        Per-Asset Sentiment
                      </h4>
                      <AssetChips assets={assetChips} />
                    </div>
                  )}
                </div>
              </div>

              {components && <ComponentCards components={components} />}

              <div className="grid gap-6 lg:grid-cols-2">
                {/* news sentiment */}
                <div className="rounded-xl border border-border bg-card/60 p-5">
                  <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
                    <Newspaper className="h-4 w-4 text-warn" aria-hidden="true" /> News
                    Sentiment
                  </h3>
                  {newsSentiment.length === 0 ? (
                    <EmptyState
                      title="No scored headlines yet"
                      hint="Headlines appear here once the engine scores the incoming news feed"
                    />
                  ) : (
                    <ul className="max-h-80 space-y-2 overflow-y-auto pr-1">
                      {newsSentiment.map((n, i) => (
                        <li
                          key={`${i}-${n.title}`}
                          className="flex items-start justify-between gap-3 rounded-lg border border-border bg-background px-3 py-2 transition hover:border-input"
                        >
                          <div className="min-w-0">
                            <p className="text-sm leading-snug text-foreground/90">{n.title}</p>
                            <p className="mt-0.5 text-[11px] text-muted-foreground/60">
                              {n.source || "news"}
                              {n.ts ? ` · ${fmtTime(n.ts)}` : ""}
                            </p>
                          </div>
                          <SentimentPill v={n.sentiment} />
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* trader sentiments (existing platform-position sentiment) */}
                <TraderSentimentsCard sentiments={sentiments} />
              </div>
            </>
          )}

          {/* platform-position sentiment is independent of the engine — always visible */}
          {sentStatus !== "ready" && <TraderSentimentsCard sentiments={sentiments} />}
        </TabsContent>

        {/* ------------------------------------------------ Events */}
        <TabsContent value="events" className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-5">
            <div className="rounded-xl border border-border bg-card/60 p-5 lg:col-span-2">
              <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
                <CalendarDays className="h-4 w-4 text-warn" aria-hidden="true" /> Economic
                Calendar
              </h3>
              {calendar.length === 0 ? (
                <EmptyState title="No upcoming events" hint="The calendar fills from the feed" />
              ) : (
                <div className="max-h-[28rem] space-y-2 overflow-y-auto pr-1">
                  {calendar.slice(0, 12).map((e, i) => (
                    <div
                      key={i}
                      className="flex items-center justify-between rounded-lg border border-border bg-background px-3 py-2 text-sm transition hover:border-input"
                    >
                      <div>
                        <div className="text-foreground/90">{e.event}</div>
                        <div className="text-xs text-muted-foreground">
                          {e.date} {e.time || ""} · {e.currency}
                        </div>
                      </div>
                      <span
                        className={`rounded border px-2 py-0.5 text-xs ${IMPACT_TONE[e.impact] || IMPACT_TONE.low}`}
                      >
                        {e.impact}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-border bg-card/60 p-5 lg:col-span-3">
              <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
                <Newspaper className="h-4 w-4 text-warn" aria-hidden="true" /> News
              </h3>
              {news.length === 0 ? (
                <EmptyState title="No headlines right now" hint="The news feed refreshes automatically" />
              ) : (
                <div className="max-h-[28rem] space-y-2 overflow-y-auto pr-1">
                  {news.slice(0, 12).map((n, i) => (
                    <div
                      key={`${i}-${n.title}`}
                      className="rounded-lg border border-border bg-background p-3 transition hover:border-input"
                    >
                      <div className="mb-1 flex items-center gap-2 text-xs">
                        <span className="rounded bg-warn-soft px-1.5 py-0.5 text-warn">
                          {n.tag}
                        </span>
                        <span className="text-muted-foreground/60">{n.source}</span>
                      </div>
                      <div className="text-sm font-medium text-foreground/90">{n.title}</div>
                      <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">{n.summary}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
