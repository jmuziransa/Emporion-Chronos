"use client";

import { useEffect, useState } from "react";
import { api, fmtMoney } from "@/lib/api";
import { useRouter } from "next/navigation";
import type { PortfolioOverview } from "@/lib/types";
import { StatCard, EmptyState, StatusBadge } from "./bits";
import { EventFeed } from "./EventFeed";
import { AreaChart, Area, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";

export function OverviewView() {
  const [overview, setOverview] = useState<PortfolioOverview | null>(null);
  const [curve, setCurve] = useState<Array<{ ts: string; equity: number }>>([]);
  const [copiers, setCopiers] = useState<Array<{ id: string; name: string; status: string; master_label: string; stats: Record<string, number> }>>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      const [ov, cv, cp] = await Promise.all([
        api.get<PortfolioOverview>("analytics/overview"),
        api.get<{ points: Array<{ ts: string; equity: number }> }>("analytics/equity-curve?limit=300"),
        api.get<{ copiers: Array<{ id: string; name: string; status: string; master_label: string; stats: Record<string, number> }> }>("copiers"),
      ]);
      if (!alive) return;
      if (ov.ok) setOverview(ov.data);
      if (cv.ok) setCurve(cv.data.points || []);
      if (cp.ok) setCopiers(cp.data.copiers || []);
      setLoading(false);
    };
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    const t = setInterval(load, 5000);
    return () => {
      alive = false;
      clearTimeout(initial);
      clearInterval(t);
    };
  }, []);

  const router = useRouter();

  if (loading) {
    return (
      <div className="grid gap-4 md:grid-cols-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="h-28 animate-pulse rounded-xl bg-zinc-900/60" />
        ))}
      </div>
    );
  }

  const plTone = (overview?.total_pl ?? 0) >= 0 ? "up" : "down";
  const roiTone = (overview?.roi_pct ?? 0) >= 0 ? "up" : "down";
  const chartData = curve.map((p) => ({
    t: new Date(p.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    equity: p.equity,
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Portfolio Equity" value={fmtMoney(overview?.total_equity)} sub={`${overview?.accounts ?? 0} connected accounts`} />
        <StatCard
          label="Total P/L"
          value={fmtMoney(overview?.total_pl)}
          tone={plTone}
          sub={`ROI ${overview?.roi_pct?.toFixed(2) ?? "0.00"}%`}
        />
        <StatCard
          label="Win Rate"
          value={`${overview?.win_rate_pct ?? 0}%`}
          sub={`${overview?.trades ?? 0} closed trades`}
        />
        <StatCard
          label="Active Copiers"
          value={String(copiers.filter((c) => c.status === "active").length)}
          sub={`${copiers.length} total · ${overview?.open_positions ?? 0} open positions`}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-zinc-200">Equity Curve — Portfolio</h3>
          {chartData.length >= 2 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <defs>
                    <linearGradient id="eqFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#f59e0b" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#f59e0b" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
                  <XAxis dataKey="t" stroke="#52525b" fontSize={10} tickLine={false} />
                  <YAxis stroke="#52525b" fontSize={10} tickLine={false} domain={["auto", "auto"]} width={60} />
                  <Tooltip
                    contentStyle={{ background: "#18181b", border: "1px solid #3f3f46", borderRadius: 8, fontSize: 12 }}
                    labelStyle={{ color: "#a1a1aa" }}
                  />
                  <Area type="monotone" dataKey="equity" stroke="#f59e0b" strokeWidth={2} fill="url(#eqFill)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="Equity curve builds as your accounts trade" hint="Snapshots are taken on every engine cycle and account sync" />
          )}
        </div>

        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-zinc-200">Live Event Feed</h3>
          <EventFeed height="h-[19rem]" />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-zinc-200">Accounts</h3>
          {overview?.per_account?.length ? (
            <div className="space-y-2">
              {overview.per_account.map((a) => (
                <button
                  key={a.account_id}
                  onClick={() => router.push("/dashboard/accounts")}
                  className="flex w-full items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950/50 px-3 py-2 text-left transition hover:border-amber-500/40"
                >
                  <div>
                    <div className="text-sm font-medium text-zinc-200">{a.label}</div>
                    <div className="text-xs text-zinc-500">{a.platform.toUpperCase()} · {a.open_positions} open</div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-sm text-zinc-200">{fmtMoney(a.equity, a.currency)}</div>
                    <div className={`font-mono text-xs ${(a.total_pl ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {a.total_pl >= 0 ? "+" : ""}{a.total_pl.toFixed(2)}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState title="No accounts yet" hint="Bind your first account in the Accounts tab" />
          )}
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-zinc-200">Copiers</h3>
          {copiers.length ? (
            <div className="space-y-2">
              {copiers.map((c) => (
                <button
                  key={c.id}
                  onClick={() => router.push("/dashboard/copier")}
                  className="flex w-full items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950/50 px-3 py-2 text-left transition hover:border-amber-500/40"
                >
                  <div>
                    <div className="text-sm font-medium text-zinc-200">{c.name}</div>
                    <div className="text-xs text-zinc-500">Master: {c.master_label}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-zinc-500">
                      {c.stats?.confirmed ?? 0} copied
                    </span>
                    <StatusBadge status={c.status} />
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState title="No copiers yet" hint="Create one in the Copiers tab to start mirroring trades" />
          )}
        </div>
      </div>
    </div>
  );
}
