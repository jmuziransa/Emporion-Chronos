"use client";

import { useEffect, useState } from "react";
import { api, fmtMoney } from "@/lib/api";
import type { PortfolioOverview } from "@/lib/types";
import { StatCard, EmptyState, SkeletonRows, PctBadge } from "./bits";
import { LineChart, Line, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";

export function AnalyticsView() {
  const [overview, setOverview] = useState<PortfolioOverview | null>(null);
  const [curves, setCurves] = useState<Record<string, Array<{ ts: string; equity: number }>>>({});

  useEffect(() => {
    let alive = true;
    (async () => {
      const res = await api.get<PortfolioOverview>("analytics/overview");
      if (!alive || !res.ok) return;
      setOverview(res.data);
      const curveResults = await Promise.all(
        (res.data.per_account || []).map(async (a) => {
          const cr = await api.get<{ points: Array<{ ts: string; equity: number }> }>(
            `analytics/equity-curve?account_id=${a.account_id}&limit=200`
          );
          return [a.account_id, cr.ok ? cr.data.points || [] : []] as const;
        })
      );
      if (alive) setCurves(Object.fromEntries(curveResults));
    })();
    return () => {
      alive = false;
    };
  }, []);

  if (!overview) return <SkeletonRows rows={5} />;

  const series = Object.entries(curves).filter(([, pts]) => pts.length >= 2);
  const palette = ["#f59e0b", "#10b981", "#ef4444", "#a78bfa", "#38bdf8"];
  const merged: Array<Record<string, number | string>> = [];
  if (series.length) {
    const len = Math.max(...series.map(([, pts]) => pts.length));
    for (let i = 0; i < len; i++) {
      const row: Record<string, number | string> = {
        t: new Date(String(series[0][1][Math.min(i, series[0][1].length - 1)].ts)).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
      };
      series.forEach(([id, pts], idx) => {
        const label = overview.per_account.find((a) => a.account_id === id)?.label || id.slice(0, 6);
        row[label] = pts[Math.min(i, pts.length - 1)]?.equity ?? null;
      });
      merged.push(row);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-zinc-100">Analyzer</h2>
        <p className="text-sm text-zinc-500">ROI, win rate, drawdown and P/L across every connected account.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total P/L" value={fmtMoney(overview.total_pl)} tone={overview.total_pl >= 0 ? "up" : "down"} sub={`of ${fmtMoney(overview.total_initial)} initial`} />
        <StatCard label="ROI" value={`${overview.roi_pct.toFixed(2)}%`} tone={overview.roi_pct >= 0 ? "up" : "down"} />
        <StatCard label="Win Rate" value={`${overview.win_rate_pct}%`} sub={`${overview.trades} closed trades`} />
        <StatCard label="Max Drawdown" value={`${overview.max_drawdown_pct}%`} tone={overview.max_drawdown_pct > 20 ? "down" : "neutral"} />
      </div>

      {merged.length >= 2 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-zinc-200">Equity Curves by Account</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={merged}>
                <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
                <XAxis dataKey="t" stroke="#52525b" fontSize={10} tickLine={false} />
                <YAxis stroke="#52525b" fontSize={10} tickLine={false} domain={["auto", "auto"]} width={60} />
                <Tooltip contentStyle={{ background: "#18181b", border: "1px solid #3f3f46", borderRadius: 8, fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {Object.keys(merged[0])
                  .filter((k) => k !== "t")
                  .map((label, i) => (
                    <Line key={label} type="monotone" dataKey={label} stroke={palette[i % palette.length]} strokeWidth={2} dot={false} />
                  ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      ) : (
        <EmptyState title="Not enough equity history yet" hint="Curves build as the engine cycles and accounts sync" />
      )}

      <div className="overflow-hidden rounded-xl border border-zinc-800">
        {overview.per_account.length === 0 ? (
          <div className="bg-zinc-900/60 p-4">
            <EmptyState title="No accounts to analyze" />
          </div>
        ) : (
          <table className="w-full bg-zinc-900/60 text-sm">
            <thead>
              <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wide text-zinc-500">
                <th className="px-3 py-2.5">Account</th>
                <th className="px-3 py-2.5 text-right">Equity</th>
                <th className="px-3 py-2.5 text-right">Realized</th>
                <th className="px-3 py-2.5 text-right">Unrealized</th>
                <th className="px-3 py-2.5 text-right">ROI</th>
                <th className="px-3 py-2.5 text-right">Win Rate</th>
                <th className="px-3 py-2.5 text-right">Trades</th>
                <th className="px-3 py-2.5 text-right">Max DD</th>
                <th className="px-3 py-2.5 text-right">PF</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {overview.per_account.map((a) => (
                <tr key={a.account_id} className="text-zinc-300">
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-zinc-100">{a.label}</div>
                    <div className="text-[10px] uppercase text-zinc-500">{a.platform}</div>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono">{fmtMoney(a.equity, a.currency)}</td>
                  <td className="px-3 py-2.5 text-right font-mono">
                    <span className={a.realized_pl >= 0 ? "text-emerald-400" : "text-red-400"}>
                      {a.realized_pl >= 0 ? "+" : ""}{a.realized_pl.toFixed(2)}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono">
                    <span className={a.unrealized_pl >= 0 ? "text-emerald-400" : "text-red-400"}>
                      {a.unrealized_pl >= 0 ? "+" : ""}{a.unrealized_pl.toFixed(2)}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right"><PctBadge value={a.roi_pct} /></td>
                  <td className="px-3 py-2.5 text-right font-mono">{a.win_rate_pct}%</td>
                  <td className="px-3 py-2.5 text-right font-mono">{a.trades}</td>
                  <td className="px-3 py-2.5 text-right font-mono text-red-400">{a.max_drawdown_pct}%</td>
                  <td className="px-3 py-2.5 text-right font-mono">{a.profit_factor === Infinity ? "∞" : a.profit_factor}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
