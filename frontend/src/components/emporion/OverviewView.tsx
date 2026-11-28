"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { api, fmtMoney, fmtNum, fmtPct } from "@/lib/api";
import { StatCard, SkeletonRows } from "@/components/emporion/bits";
import { EmptyState, EquityChart, SectionHeader } from "@/components/emporion/v3/bits";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Activity,
  ArrowLeftRight,
  Beaker,
  Bot,
  Bell,
  Copy,
  FlaskConical,
  LayoutDashboard,
  RefreshCw,
  ShieldAlert,
  Sigma,
  Store,
  Target,
  TrendingDown,
  TrendingUp,
} from "lucide-react";

/* ------------------------------ types ------------------------------ */
/* Matches GET /api/v1/overview exactly. */

interface CatCopier {
  label: string;
  pnl: number;
  trades: number;
  active: number;
}
interface CatStrategies {
  label: string;
  pnl: number;
  trades: number;
  active: number;
}
interface CatLab {
  label: string;
  pnl: number;
  trades: number;
  active: number;
}
interface CatBacktest {
  label: string;
  runs: number;
  best_sharpe: number | null;
}
interface CatQuant {
  label: string;
  jobs: number;
}
interface CatAI {
  label: string;
  committee_runs: number;
}
interface CatMarketplace {
  label: string;
  revenue: number;
  listings: number;
  subs: number;
}
interface CatRisk {
  label: string;
  kill_switch: boolean;
  automation_rules: number;
}
interface CatMonitoring {
  label: string;
  alerts: number;
  engines_up: number;
  engines_total: number;
}
interface ByCategory {
  copier: CatCopier;
  strategies: CatStrategies;
  lab: CatLab;
  backtest: CatBacktest;
  quant: CatQuant;
  ai: CatAI;
  marketplace: CatMarketplace;
  risk: CatRisk;
  monitoring: CatMonitoring;
}
interface OverviewAlert {
  id: string;
  severity: string;
  message: string;
  created_at: string;
}
interface EngineState {
  name: string;
  state: string;
}
interface OverviewData {
  total_revenue: number;
  total_pnl: number;
  win_rate: number;
  sharpe: number | null;
  max_dd: number;
  open_positions: number;
  by_category: ByCategory;
  equity_curve: Array<{ ts: string; equity: number }>;
  alerts: OverviewAlert[];
  engines: Record<string, EngineState>;
}

/* --------------------------- subcomponents ------------------------- */

function CategoryCard({
  title,
  route,
  icon,
  children,
}: {
  title: string;
  route: string;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <Link
      href={route}
      className="group rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 transition hover:border-amber-500/40 hover:bg-zinc-900"
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-amber-400">{icon}</span>
          <span className="text-sm font-semibold text-zinc-200">{title}</span>
        </div>
        <span className="text-xs text-zinc-600 transition group-hover:translate-x-0.5 group-hover:text-amber-400">
          →
        </span>
      </div>
      <div className="mt-3 space-y-1">{children}</div>
    </Link>
  );
}

function StatLine({
  label,
  value,
  tone,
}: {
  label: string;
  value: ReactNode;
  tone?: "up" | "down";
}) {
  return (
    <div className="flex items-center justify-between text-xs">
      <span className="text-zinc-500">{label}</span>
      <span
        className={cn(
          "font-mono tabular-nums",
          tone === "up" && "text-emerald-400",
          tone === "down" && "text-red-400",
          !tone && "text-zinc-200"
        )}
      >
        {value}
      </span>
    </div>
  );
}

const SEV_STYLE: Record<string, string> = {
  critical: "bg-red-500/10 text-red-400 border-red-500/30",
  error: "bg-red-500/10 text-red-400 border-red-500/30",
  high: "bg-red-500/10 text-red-400 border-red-500/30",
  warning: "bg-amber-500/10 text-amber-400 border-amber-500/30",
  warn: "bg-amber-500/10 text-amber-400 border-amber-500/30",
  medium: "bg-amber-500/10 text-amber-400 border-amber-500/30",
  info: "bg-sky-500/10 text-sky-400 border-sky-500/30",
  low: "bg-zinc-500/10 text-zinc-400 border-zinc-500/30",
};

function severityClass(sev: string): string {
  return SEV_STYLE[sev?.toLowerCase()] ?? SEV_STYLE.low;
}

function EngineChip({ engine }: { engine: EngineState }) {
  const s = (engine.state || "").toLowerCase();
  const tone = ["error", "failed", "degraded", "crashed"].includes(s)
    ? "border-red-500/30 bg-red-500/10 text-red-400"
    : s === "running"
      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
      : "border-zinc-600/40 bg-zinc-500/10 text-zinc-400";
  const dot = tone.includes("red")
    ? "bg-red-400"
    : tone.includes("emerald")
      ? "bg-emerald-400"
      : "bg-zinc-500";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
        tone
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", dot)} />
      {engine.name}
      <span className="text-zinc-500">· {engine.state}</span>
    </span>
  );
}

/* ------------------------------ view ------------------------------- */

export function OverviewView() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let alive = true;
    let first = true;
    const load = async () => {
      const res = await api.get<OverviewData>("overview");
      if (!alive) return;
      if (res.ok && res.data) {
        setData(res.data);
        setError(null);
        setUpdatedAt(new Date());
      } else if (first) {
        setError("Overview service is warming up — data appears automatically once engines report.");
      }
      first = false;
      setLoading(false);
    };
    load();
    const t = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [reloadKey]);

  if (loading && !data) {
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-28 animate-pulse rounded-xl bg-zinc-900/60" />
          ))}
        </div>
        <div className="h-72 animate-pulse rounded-xl bg-zinc-900/60" />
        <SkeletonRows rows={4} />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="space-y-6">
        <SectionHeader
          title="Overview"
          sub="Platform-wide performance across every engine"
          icon={<LayoutDashboard className="h-5 w-5" />}
        />
        <Alert variant="destructive">
          <RefreshCw className="h-4 w-4" />
          <AlertTitle>No overview data</AlertTitle>
          <AlertDescription>
            {error ?? "The overview endpoint did not return data."}
          </AlertDescription>
        </Alert>
        <div>
          <Button
            variant="outline"
            className="border-zinc-700"
            onClick={() => {
              setLoading(true);
              setReloadKey((k) => k + 1);
            }}
          >
            <RefreshCw className="mr-1 h-4 w-4" /> Retry
          </Button>
        </div>
      </div>
    );
  }

  const cat = data.by_category;
  const pnlTone = data.total_pnl >= 0 ? "up" : "down";
  const curve = data.equity_curve ?? [];
  const engines = Object.values(data.engines ?? {});
  const alerts = data.alerts ?? [];

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Overview"
        sub="Platform-wide performance across every engine"
        icon={<LayoutDashboard className="h-5 w-5" />}
        action={
          updatedAt ? (
            <span className="rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-500">
              auto-refresh 15s · updated {updatedAt.toLocaleTimeString()}
            </span>
          ) : undefined
        }
      />

      {error && (
        <Alert className="border-amber-500/30 bg-amber-500/5 text-amber-300">
          <RefreshCw className="h-4 w-4" />
          <AlertTitle>Live refresh in progress</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* hero stats */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Total Revenue" value={fmtMoney(data.total_revenue)} sub="marketplace + subscriptions" />
        <StatCard
          label="Total PnL"
          value={fmtMoney(data.total_pnl)}
          tone={pnlTone}
          sub="all trading engines"
          icon={pnlTone === "up" ? <TrendingUp className="h-4 w-4" /> : <TrendingDown className="h-4 w-4" />}
        />
        <StatCard label="Win Rate" value={`${fmtNum(data.win_rate, 1)}%`} sub="closed trades" icon={<Target className="h-4 w-4" />} />
        <StatCard
          label="Sharpe"
          value={data.sharpe == null ? "—" : fmtNum(data.sharpe, 2)}
          sub={data.sharpe == null ? "not enough history" : "risk-adjusted return"}
          icon={<Sigma className="h-4 w-4" />}
        />
        <StatCard label="Max Drawdown" value={fmtPct(data.max_dd)} tone="down" sub="peak-to-trough" icon={<TrendingDown className="h-4 w-4" />} />
        <StatCard label="Open Positions" value={fmtNum(data.open_positions, 0)} sub="across accounts" icon={<ArrowLeftRight className="h-4 w-4" />} />
      </div>

      {/* equity curve */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
        <h3 className="mb-3 text-sm font-semibold text-zinc-200">Equity Curve — Portfolio</h3>
        {curve.length >= 2 ? (
          <EquityChart points={curve} height={264} />
        ) : (
          <EmptyState
            title="Equity curve builds as your accounts trade"
            hint="Snapshots are taken on every engine cycle and account sync."
          />
        )}
      </div>

      {/* category grid 3x3 */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <CategoryCard title={cat.copier.label} route="/dashboard/copier" icon={<Copy className="h-4 w-4" />}>
          <StatLine label="PnL" value={fmtMoney(cat.copier.pnl)} tone={cat.copier.pnl >= 0 ? "up" : "down"} />
          <StatLine label="Trades" value={fmtNum(cat.copier.trades, 0)} />
          <StatLine label="Active" value={fmtNum(cat.copier.active, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.strategies.label} route="/dashboard/strategies" icon={<FlaskConical className="h-4 w-4" />}>
          <StatLine label="PnL" value={fmtMoney(cat.strategies.pnl)} tone={cat.strategies.pnl >= 0 ? "up" : "down"} />
          <StatLine label="Trades" value={fmtNum(cat.strategies.trades, 0)} />
          <StatLine label="Active" value={fmtNum(cat.strategies.active, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.lab.label} route="/dashboard/strategies" icon={<Beaker className="h-4 w-4" />}>
          <StatLine label="PnL" value={fmtMoney(cat.lab.pnl)} tone={cat.lab.pnl >= 0 ? "up" : "down"} />
          <StatLine label="Trades" value={fmtNum(cat.lab.trades, 0)} />
          <StatLine label="Active" value={fmtNum(cat.lab.active, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.backtest.label} route="/dashboard/backtests" icon={<FlaskConical className="h-4 w-4" />}>
          <StatLine label="Runs" value={fmtNum(cat.backtest.runs, 0)} />
          <StatLine
            label="Best Sharpe"
            value={cat.backtest.best_sharpe == null ? "—" : fmtNum(cat.backtest.best_sharpe, 2)}
            tone={cat.backtest.best_sharpe != null && cat.backtest.best_sharpe >= 0 ? "up" : "down"}
          />
        </CategoryCard>

        <CategoryCard title={cat.quant.label} route="/dashboard/quant" icon={<Sigma className="h-4 w-4" />}>
          <StatLine label="Research jobs" value={fmtNum(cat.quant.jobs, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.ai.label} route="/dashboard/agents" icon={<Bot className="h-4 w-4" />}>
          <StatLine label="Committee runs" value={fmtNum(cat.ai.committee_runs, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.marketplace.label} route="/dashboard/marketplace" icon={<Store className="h-4 w-4" />}>
          <StatLine label="Revenue" value={fmtMoney(cat.marketplace.revenue)} tone={cat.marketplace.revenue >= 0 ? "up" : "down"} />
          <StatLine label="Listings" value={fmtNum(cat.marketplace.listings, 0)} />
          <StatLine label="Subscribers" value={fmtNum(cat.marketplace.subs, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.risk.label} route="/dashboard/risk" icon={<ShieldAlert className="h-4 w-4" />}>
          <StatLine
            label="Kill switch"
            value={cat.risk.kill_switch ? "ENGAGED" : "off"}
            tone={cat.risk.kill_switch ? "down" : undefined}
          />
          <StatLine label="Automation rules" value={fmtNum(cat.risk.automation_rules, 0)} />
        </CategoryCard>

        <CategoryCard title={cat.monitoring.label} route="/dashboard/monitoring" icon={<Activity className="h-4 w-4" />}>
          <StatLine label="Alerts" value={fmtNum(cat.monitoring.alerts, 0)} />
          <StatLine
            label="Engines up"
            value={`${fmtNum(cat.monitoring.engines_up, 0)} / ${fmtNum(cat.monitoring.engines_total, 0)}`}
          />
        </CategoryCard>
      </div>

      {/* alerts + engines */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 lg:col-span-2">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <Bell className="h-4 w-4 text-amber-400" /> Alerts
            <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-xs text-zinc-400">{alerts.length}</span>
          </h3>
          {alerts.length === 0 ? (
            <EmptyState title="All clear — no alerts" hint="Risk and monitoring engines post alerts here." />
          ) : (
            <div className="max-h-64 space-y-2 overflow-y-auto">
              {alerts.slice(0, 10).map((a) => (
                <div
                  key={a.id}
                  className="flex items-start gap-3 rounded-lg border border-zinc-800 bg-zinc-950/50 px-3 py-2"
                >
                  <span
                    className={cn(
                      "mt-0.5 inline-flex shrink-0 items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
                      severityClass(a.severity)
                    )}
                  >
                    {a.severity}
                  </span>
                  <p className="flex-1 text-sm text-zinc-300">{a.message}</p>
                  <span className="shrink-0 text-xs text-zinc-600">
                    {new Date(a.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-zinc-200">
            Engines <span className="ml-1 text-xs font-normal text-zinc-500">{engines.length} registered</span>
          </h3>
          {engines.length === 0 ? (
            <EmptyState title="No engines reporting" hint="Engine states appear once the hub boots." />
          ) : (
            <div className="flex flex-wrap gap-2">
              {engines.map((e) => (
                <EngineChip key={e.name} engine={e} />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
