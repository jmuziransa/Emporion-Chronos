"use client";

/**
 * v3 shared building blocks (FE-2).
 *
 * Kept separate from `components/emporion/bits.tsx` (v2) and any other
 * agent's `v3/bits.tsx` — everything here is self-contained and uses
 * clearly distinct names.
 */

import { cn } from "@/lib/utils";
import { fmtNum } from "@/lib/api";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

/* ------------------------------------------------------------------ helpers */

/**
 * Normalize list responses: `T[]`, `{items: T[]}` (task contract) or the
 * routers' actual envelopes (`{rules: …}`, `{runs: …}`, `{listings: …}`, …).
 */
export function itemsOf<T>(
  data: T[] | { [k: string]: unknown } | null | undefined,
  ...altKeys: string[]
): T[] {
  if (data == null) return [];
  if (Array.isArray(data)) return data;
  if (typeof data === "object") {
    const obj = data as { [k: string]: unknown };
    for (const k of ["items", ...altKeys]) {
      if (Array.isArray(obj[k])) return obj[k] as T[];
    }
  }
  return [];
}

/** Engine confidences are 0..1; contract said 0..100 — normalize to percent. */
export function confPct(v: number | null | undefined): number {
  const n = Number(v ?? 0);
  return n >= 0 && n <= 1 ? n * 100 : n;
}

/** PUT through the Next proxy (lib/api.ts only exposes get/post/patch/del). */
export async function putProxy<T>(
  path: string,
  body: unknown
): Promise<{ ok: boolean; status: number; data: T }> {
  const res = await fetch(`/api/proxy/${path.replace(/^\//, "")}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  let data: unknown;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  return { ok: res.ok, status: res.status, data: data as T };
}

/** Broker platform → display name (never hyphenated "mt5"/"mt4" strings). */
export const PLATFORM_LABELS: Record<string, string> = {
  paper: "Paper",
  chrono_mt5: "MetaTrader 5",
  chrono_mt4: "MetaTrader 4",
  mt5: "MetaTrader 5",
  mt4: "MetaTrader 4",
  tradelocker: "TradeLocker",
  matchtrader: "Match-Trader",
  ctrader: "cTrader",
  dxtrade: "DXtrade",
  ibkr: "Interactive Brokers",
  alpaca: "Alpaca",
  tradier: "Tradier",
  crypto: "Crypto Exchange",
};

export function platformLabel(p: string | null | undefined): string {
  if (!p) return "—";
  return PLATFORM_LABELS[p] ?? p.replace(/_/g, " ");
}

/* ------------------------------------------------------------- small blocks */

export function Toolbar({
  title,
  subtitle,
  kicker,
  children,
}: {
  title: string;
  subtitle?: string;
  kicker?: string;
  children?: React.ReactNode;
}) {
  /* v3.1 PageHeader-grade page anatomy: kicker + title + rule, exact type
     scale, actions optically aligned to the title baseline. */
  return (
    <div className="mb-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          {kicker && <p className="stat-label mb-1.5 text-warn">{kicker}</p>}
          <h2 className="text-xl font-semibold leading-tight tracking-tight text-foreground">
            {title}
          </h2>
          {subtitle && (
            <p className="mt-1.5 max-w-2xl text-sm leading-5 text-muted-foreground">
              {subtitle}
            </p>
          )}
        </div>
        {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
      </div>
      <div className="mt-4 rule-top" />
    </div>
  );
}

export function ListRow({
  label,
  value,
  sub,
  icon,
}: {
  label: string;
  value: React.ReactNode;
  sub?: string;
  icon?: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-border py-2.5 last:border-0">
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        {icon && <span className="text-muted-foreground">{icon}</span>}
        {label}
      </div>
      <div className="text-right">
        <div className="text-sm font-medium text-foreground/90">{value}</div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      </div>
    </div>
  );
}

/** Amber "beta" pill for the $0 / simulated era of the platform. */
export function BetaBadge({ children = "Beta" }: { children?: React.ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-md border border-warn/30 bg-warn-soft px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-warn">
      {children}
    </span>
  );
}

/** Zero-config marker used on notification channels etc. */
export function SimBadge({
  children = "Not configured — simulated",
}: {
  children?: React.ReactNode;
}) {
  return (
    <span className="inline-flex items-center rounded-md border border-input bg-accent/60 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
      {children}
    </span>
  );
}

/** Mono trigger/metric chip, e.g. `daily_drawdown_pct > 5`. */
export function MonoChip({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border border-input bg-card px-2 py-0.5 font-mono text-xs text-foreground/80",
        className
      )}
    >
      {children}
    </span>
  );
}

/* ------------------------------------------------------------------- charts */

export type ChartSeries = {
  key: string;
  label: string;
  color: string;
  type?: "line" | "area";
};

/** Generic recharts wrapper: pass pre-shaped rows + series descriptors. */
export function DataChart({
  data,
  series,
  height = 260,
  xKey = "t",
  yDomain,
}: {
  data: Array<Record<string, string | number | null>>;
  series: ChartSeries[];
  height?: number;
  xKey?: string;
  yDomain?: ["auto" | "dataMin" | "dataMax" | number, "auto" | "dataMin" | "dataMax" | number];
}) {
  if (!data.length || !series.length) return null;
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <defs>
            {series
              .filter((s) => s.type === "area")
              .map((s) => (
                <linearGradient key={s.key} id={`ec-grad-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={s.color} stopOpacity={0.35} />
                  <stop offset="100%" stopColor={s.color} stopOpacity={0.02} />
                </linearGradient>
              ))}
          </defs>
          <CartesianGrid stroke="#2d2921" strokeDasharray="3 3" />
          <XAxis dataKey={xKey} stroke="#867d68" fontSize={10} tickLine={false} minTickGap={28} />
          <YAxis
            stroke="#867d68"
            fontSize={10}
            tickLine={false}
            width={64}
            domain={yDomain ?? (["auto", "auto"] as const)}
            tickFormatter={(v: number) => fmtNum(v, 0)}
          />
          <Tooltip
            contentStyle={{
              background: "#221f19",
              border: "1px solid #443d2e",
              borderRadius: 8,
              fontSize: 12,
            }}
          />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          {series.map((s) =>
            s.type === "area" ? (
              <Area
                key={s.key}
                type="monotone"
                dataKey={s.key}
                name={s.label}
                stroke={s.color}
                fill={`url(#ec-grad-${s.key})`}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            ) : (
              <Line
                key={s.key}
                type="monotone"
                dataKey={s.key}
                name={s.label}
                stroke={s.color}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            )
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Correlation matrix grid: -1 (red) → 0 (zinc) → +1 (emerald). */
export function Heatmap({ keys, matrix }: { keys: string[]; matrix: number[][] }) {
  if (!keys.length || !matrix.length) return null;
  const cellColor = (v: number): string => {
    const a = Math.min(Math.abs(v), 1);
    return v >= 0
      ? `rgba(16,185,129,${0.08 + a * 0.72})`
      : `rgba(239,68,68,${0.08 + a * 0.72})`;
  };
  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-1">
        <thead>
          <tr>
            <th />
            {keys.map((k) => (
              <th
                key={k}
                className="px-1 pb-1 text-[10px] font-medium uppercase tracking-wide text-muted-foreground"
              >
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={keys[i] ?? i}>
              <th className="pr-2 text-right text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                {keys[i] ?? i}
              </th>
              {row.map((v, j) => (
                <td
                  key={j}
                  title={`${keys[i] ?? i} × ${keys[j] ?? j}: ${fmtNum(Number(v), 2)}`}
                  className="h-9 w-16 rounded text-center font-mono text-xs tabular-nums text-foreground"
                  style={{ backgroundColor: cellColor(Number(v)) }}
                >
                  {fmtNum(Number(v), 2)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Semicircle score gauge (sentiment / confidence / scores 0..100). */
export function Gauge({
  value,
  min = 0,
  max = 100,
  label,
  size = 170,
  tone,
}: {
  value: number;
  min?: number;
  max?: number;
  label?: string;
  size?: number;
  tone?: "amber" | "emerald" | "red";
}) {
  const span = max - min || 1;
  const ratio = Math.max(0, Math.min(1, (value - min) / span));
  const r = 80;
  const cx = 100;
  const cy = 100;
  const half = Math.PI * r;
  const color = tone === "emerald" ? "#10b981" : tone === "red" ? "#ef4444" : "#f59e0b";
  const arc = `M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`;
  return (
    <svg viewBox="0 0 200 112" width={size} height={(size * 112) / 200} role="img">
      <path d={arc} fill="none" stroke="#2d2921" strokeWidth={14} strokeLinecap="round" />
      <path
        d={arc}
        fill="none"
        stroke={color}
        strokeWidth={14}
        strokeLinecap="round"
        strokeDasharray={`${ratio * half} ${half}`}
      />
      <text
        x={100}
        y={88}
        textAnchor="middle"
        fontSize={30}
        fontWeight={600}
        className="fill-zinc-100 font-mono"
      >
        {fmtNum(value, 0)}
      </text>
      {label && (
        <text x={100} y={104} textAnchor="middle" fontSize={10} className="fill-zinc-500">
          {label}
        </text>
      )}
    </svg>
  );
}
