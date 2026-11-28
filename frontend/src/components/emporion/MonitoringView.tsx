"use client";

import { useCallback, useEffect, useState } from "react";
import { api, fmtMoney, fmtTime } from "@/lib/api";
import type { MonitorAlert, MonitorOverview } from "@/lib/types";
import { EmptyState, PlatformBadge, SkeletonRows, StatusBadge } from "./bits";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import {
  Activity,
  AlertTriangle,
  BellRing,
  Copy,
  ExternalLink,
  Eye,
  Gauge,
  BrainCircuit,
  Split,
  RefreshCw,
} from "lucide-react";

const MONITOR_URL =
  process.env.NEXT_PUBLIC_MONITOR_EMBED_URL || "http://localhost:3080";

const ENGINE_ICONS: Record<string, React.ReactNode> = {
  copying: <Copy className="h-4 w-4" />,
  execution: <Split className="h-4 w-4" />,
  strategies: <BrainCircuit className="h-4 w-4" />,
  monitoring: <Eye className="h-4 w-4" />,
};

const SEVERITY_TONE: Record<string, string> = {
  critical: "border-red-500/40 bg-red-500/10 text-red-300",
  warning: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  info: "border-zinc-700 bg-zinc-800/50 text-zinc-300",
};

export function MonitoringView() {
  const [overview, setOverview] = useState<MonitorOverview | null>(null);
  const [alerts, setAlerts] = useState<MonitorAlert[] | null>(null);
  const [showMonitor, setShowMonitor] = useState(false);

  const load = useCallback(async () => {
    const [o, a] = await Promise.all([
      api.get<MonitorOverview>("monitoring/overview"),
      api.get<{ alerts: MonitorAlert[] }>("monitoring/alerts?limit=50"),
    ]);
    if (o.ok) setOverview(o.data);
    if (a.ok) setAlerts(a.data.alerts);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  const resolve = async (id: number) => {
    const res = await api.post(`monitoring/alerts/${id}/resolve`);
    if (res.ok) {
      toast.success("Alert resolved");
      load();
    }
  };

  const engines = overview
    ? Object.entries(overview.engines)
    : null;

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">Monitoring</h2>
          <p className="text-sm text-zinc-500">
            Engine health, account connectivity, alerts — plus the worldmonitor global
            intelligence dashboard.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-500">
            {overview ? `alerts (1h): ${overview.alerts_1h}` : "…"}
          </span>
          <Button variant="outline" size="sm" className="border-zinc-700" onClick={load}>
            <RefreshCw className="mr-1 h-3.5 w-3.5" /> Refresh
          </Button>
        </div>
      </div>

      {/* engines */}
      {engines === null ? (
        <SkeletonRows rows={2} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {engines.map(([name, st]) => (
            <div key={name} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
              <div className="mb-2 flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                  <span className="text-amber-400">{ENGINE_ICONS[name] || <Activity className="h-4 w-4" />}</span>
                  {name}
                </div>
                <span
                  className={`h-2 w-2 rounded-full ${st.running ? "bg-emerald-500" : "bg-zinc-600"}`}
                  title={st.running ? "running" : "stopped"}
                />
              </div>
              <div className="space-y-1 text-xs text-zinc-500">
                <div className="flex justify-between">
                  <span>cycles</span>
                  <span className="text-zinc-300">{String(st.cycles ?? 0)}</span>
                </div>
                <div className="flex justify-between">
                  <span>last cycle</span>
                  <span className="text-zinc-300">{st.last_cycle_at ? fmtTime(st.last_cycle_at) : "—"}</span>
                </div>
                {typeof st.active_smart_orders === "number" && (
                  <div className="flex justify-between">
                    <span>active smart orders</span>
                    <span className="text-zinc-300">{st.active_smart_orders}</span>
                  </div>
                )}
                {typeof st.active_strategies === "number" && (
                  <div className="flex justify-between">
                    <span>active strategies</span>
                    <span className="text-zinc-300">{st.active_strategies}</span>
                  </div>
                )}
                {st.last_error ? (
                  <div className="truncate text-red-400" title={String(st.last_error)}>
                    {String(st.last_error)}
                  </div>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        {/* accounts health */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
          <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <Gauge className="h-4 w-4 text-amber-400" /> Account Health
          </h3>
          {overview === null ? (
            <SkeletonRows rows={3} />
          ) : overview.accounts.length === 0 ? (
            <EmptyState title="No accounts" hint="Connect an account to start monitoring." />
          ) : (
            <div className="space-y-2">
              {overview.accounts.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm"
                >
                  <div className="flex items-center gap-2">
                    <PlatformBadge platform={a.platform} />
                    <span>{a.label}</span>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-zinc-400">
                    <span>{fmtMoney(a.equity)}</span>
                    <span>{a.open_positions} pos</span>
                    {a.latency_ms != null && (
                      <span className={a.latency_ms > 1500 ? "text-amber-400" : "text-emerald-400"}>
                        {a.latency_ms}ms
                      </span>
                    )}
                    <StatusBadge status={a.status} />
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* copiers + strategies quick status */}
          {overview && overview.copiers.length > 0 && (
            <div className="mt-4 space-y-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">Copiers</h4>
              {overview.copiers.map((c) => (
                <div key={c.id} className="flex items-center justify-between text-xs">
                  <span className="text-zinc-300">
                    {c.name} {c.group_id ? <span className="text-amber-400">· group</span> : null}
                  </span>
                  <span className="flex items-center gap-2 text-zinc-500">
                    {c.followers} followers · {c.open_links} open
                    {c.failures_1h > 0 && (
                      <span className="text-red-400">{c.failures_1h} fails/1h</span>
                    )}
                    <StatusBadge status={c.status} />
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* alerts */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
          <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <BellRing className="h-4 w-4 text-amber-400" /> Alerts
          </h3>
          {alerts === null ? (
            <SkeletonRows rows={3} />
          ) : alerts.length === 0 ? (
            <EmptyState title="No alerts" hint="Healthy — the monitoring engine is watching." />
          ) : (
            <div className="max-h-96 space-y-2 overflow-y-auto">
              {alerts.map((a) => (
                <div
                  key={a.id}
                  className={`rounded-lg border px-3 py-2 text-sm ${SEVERITY_TONE[a.severity] || SEVERITY_TONE.info}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 text-xs opacity-80">
                        <AlertTriangle className="h-3 w-3" />
                        {a.source} · {a.code} · {fmtTime(a.created_at)}
                      </div>
                      <div className="mt-1 text-sm">{a.message}</div>
                    </div>
                    {!a.resolved_at && (
                      <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => resolve(a.id)}>
                        Resolve
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* worldmonitor embed */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <Gauge className="h-4 w-4 text-amber-400" /> World Monitor — global intelligence dashboard
          </h3>
          <div className="flex items-center gap-2">
            {showMonitor ? (
              <Button variant="outline" size="sm" className="border-zinc-700" onClick={() => setShowMonitor(false)}>
                Hide
              </Button>
            ) : (
              <Button
                size="sm"
                className="bg-amber-500 text-zinc-950 hover:bg-amber-400"
                onClick={() => setShowMonitor(true)}
              >
                Open Monitor
              </Button>
            )}
            <a href={MONITOR_URL} target="_blank" rel="noreferrer">
              <Button variant="outline" size="sm" className="border-zinc-700">
                <ExternalLink className="mr-1 h-3.5 w-3.5" /> Full page
              </Button>
            </a>
          </div>
        </div>
        {showMonitor ? (
          <iframe
            src={MONITOR_URL}
            title="worldmonitor"
            className="h-[70vh] w-full rounded-lg border border-zinc-800 bg-zinc-950"
            allow="fullscreen"
          />
        ) : (
          <div className="rounded-lg border border-dashed border-zinc-800 bg-zinc-950 p-8 text-center">
            <p className="text-sm text-zinc-400">
              The worldmonitor dashboard runs on your server (repo vendored under{" "}
              <code className="rounded bg-zinc-800 px-1 text-xs">monitoring/worldmonitor/</code>)
              and opens right here — news, conflicts, markets and the live globe.
            </p>
            <p className="mt-2 text-xs text-zinc-600">
              Its market data also powers the Market section (quotes endpoints).
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
