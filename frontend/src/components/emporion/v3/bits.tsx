"use client";

import { useState, type CSSProperties, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { fmtNum, fmtTime } from "@/lib/api";
import { ProfitCell, SideTag } from "@/components/emporion/bits";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Braces, Inbox } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

/** List endpoints may return `{items:[...]}` or a bare array — normalize. */
export function asList<T>(data: T[] | { items?: T[] } | null | undefined): T[] {
  if (Array.isArray(data)) return data;
  return data?.items ?? [];
}

export interface EquityPoint {
  ts: string;
  equity: number;
}

export interface TradeRow {
  side: string;
  entry_ts: string;
  entry_price: number;
  exit_ts: string;
  exit_price: number;
  size: number;
  pnl: number;
  pnl_pct: number;
}

export type MetricTone = "neutral" | "up" | "down";

export interface MetricItem {
  label: string;
  value: string;
  tone?: MetricTone;
  sub?: string;
}

const CHART_TOOLTIP: CSSProperties = {
  background: "#18181b",
  border: "1px solid #3f3f46",
  borderRadius: 8,
  fontSize: 12,
};

function compactNum(v: number): string {
  if (!Number.isFinite(v)) return "—";
  if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (Math.abs(v) >= 1_000) return `${(v / 1_000).toFixed(1)}k`;
  return String(Math.round(v * 100) / 100);
}

/** Short datetime label for table cells (keeps the date for backtest data). */
export function shortTs(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString([], {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function toDrawdown(points: EquityPoint[]): Array<{ t: string; dd: number }> {
  let peak = -Infinity;
  return points.map((p) => {
    const eq = Number(p.equity) || 0;
    if (eq > peak) peak = eq;
    const dd = peak > 0 ? (eq / peak - 1) * 100 : 0;
    return { t: fmtTime(p.ts), dd: Number(dd.toFixed(2)) };
  });
}

/* ------------------------------------------------------------------ */
/* Section header / key-value / metrics                                */
/* ------------------------------------------------------------------ */

export function SectionHeader({
  title,
  sub,
  icon,
  action,
}: {
  title: string;
  sub?: string;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex items-start gap-2.5">
        {icon && <span className="mt-0.5 text-amber-400">{icon}</span>}
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">{title}</h2>
          {sub && <p className="text-sm text-zinc-500">{sub}</p>}
        </div>
      </div>
      {action}
    </div>
  );
}

export function KVRow({
  label,
  value,
  tone,
}: {
  label: string;
  value: ReactNode;
  tone?: MetricTone;
}) {
  return (
    <div className="flex items-center justify-between border-b border-zinc-800/60 py-1.5 text-sm last:border-0">
      <span className="text-zinc-500">{label}</span>
      <span
        className={cn(
          "font-mono tabular-nums",
          tone === "up" && "text-emerald-400",
          tone === "down" && "text-red-400",
          (!tone || tone === "neutral") && "text-zinc-200"
        )}
      >
        {value}
      </span>
    </div>
  );
}

export function MetricGrid({ items, cols = 4 }: { items: MetricItem[]; cols?: 2 | 3 | 4 }) {
  return (
    <div
      className={cn(
        "grid gap-2",
        cols === 2 && "grid-cols-2",
        cols === 3 && "grid-cols-3",
        cols === 4 && "grid-cols-2 sm:grid-cols-4"
      )}
    >
      {items.map((m) => (
        <div key={m.label} className="rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-2">
          <div className="text-[10px] font-medium uppercase tracking-wider text-zinc-500">
            {m.label}
          </div>
          <div
            className={cn(
              "mt-1 font-mono text-lg font-semibold tabular-nums",
              m.tone === "up" && "text-emerald-400",
              m.tone === "down" && "text-red-400",
              (!m.tone || m.tone === "neutral") && "text-zinc-100"
            )}
          >
            {m.value}
          </div>
          {m.sub && <div className="mt-0.5 text-[11px] text-zinc-500">{m.sub}</div>}
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* charts                                                              */
/* ------------------------------------------------------------------ */

export function EquityChart({
  points,
  height = 240,
  color = "#f59e0b",
}: {
  points: EquityPoint[];
  height?: number;
  color?: string;
}) {
  const data = points.map((p) => ({ t: fmtTime(p.ts), equity: Number(p.equity) || 0 }));
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
          <XAxis
            dataKey="t"
            stroke="#52525b"
            fontSize={10}
            tickLine={false}
            minTickGap={48}
          />
          <YAxis
            stroke="#52525b"
            fontSize={10}
            tickLine={false}
            domain={["auto", "auto"]}
            width={52}
            tickFormatter={(v: number) => compactNum(v)}
          />
          <Tooltip
            contentStyle={CHART_TOOLTIP}
            labelStyle={{ color: "#a1a1aa" }}
            formatter={(v) => [fmtNum(Number(v), 2), "Equity"]}
          />
          <Line
            type="monotone"
            dataKey="equity"
            stroke={color}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DrawdownChart({
  points,
  height = 150,
}: {
  points: EquityPoint[];
  height?: number;
}) {
  const data = toDrawdown(points);
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="ddFillV3" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#ef4444" stopOpacity={0.05} />
              <stop offset="100%" stopColor="#ef4444" stopOpacity={0.35} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
          <XAxis
            dataKey="t"
            stroke="#52525b"
            fontSize={10}
            tickLine={false}
            minTickGap={48}
          />
          <YAxis
            stroke="#52525b"
            fontSize={10}
            tickLine={false}
            domain={["auto", 0]}
            width={52}
            tickFormatter={(v: number) => `${v}%`}
          />
          <Tooltip
            contentStyle={CHART_TOOLTIP}
            labelStyle={{ color: "#a1a1aa" }}
            formatter={(v) => [`${fmtNum(Number(v), 2)}%`, "Drawdown"]}
          />
          <Area
            type="monotone"
            dataKey="dd"
            stroke="#ef4444"
            strokeWidth={1.5}
            fill="url(#ddFillV3)"
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* tables                                                              */
/* ------------------------------------------------------------------ */

function priceDigits(p: number): number {
  return Math.abs(p) >= 100 ? 2 : 5;
}

export function TradesTable({
  trades,
  maxHeight = "max-h-96",
}: {
  trades: TradeRow[];
  maxHeight?: string;
}) {
  if (!trades.length) {
    return (
      <EmptyState
        icon={<Inbox className="h-6 w-6" />}
        title="No closed trades"
        hint="Trades appear here once the run finishes with at least one fill."
      />
    );
  }
  return (
    <div className={cn("overflow-auto rounded-lg border border-zinc-800", maxHeight)}>
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-zinc-900">
          <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wider text-zinc-500">
            <th className="px-3 py-2 font-medium">Side</th>
            <th className="px-3 py-2 font-medium">Entry</th>
            <th className="px-3 py-2 font-medium">Entry px</th>
            <th className="px-3 py-2 font-medium">Exit</th>
            <th className="px-3 py-2 font-medium">Exit px</th>
            <th className="px-3 py-2 text-right font-medium">Size</th>
            <th className="px-3 py-2 text-right font-medium">PnL</th>
            <th className="px-3 py-2 text-right font-medium">PnL %</th>
          </tr>
        </thead>
        <tbody>
          {trades.map((t, i) => (
            <tr key={i} className="border-b border-zinc-800/50 last:border-0">
              <td className="px-3 py-2">
                <SideTag side={t.side} />
              </td>
              <td className="px-3 py-2 text-xs text-zinc-400">{shortTs(t.entry_ts)}</td>
              <td className="px-3 py-2 font-mono text-xs tabular-nums text-zinc-300">
                {fmtNum(t.entry_price, priceDigits(t.entry_price))}
              </td>
              <td className="px-3 py-2 text-xs text-zinc-400">{shortTs(t.exit_ts)}</td>
              <td className="px-3 py-2 font-mono text-xs tabular-nums text-zinc-300">
                {fmtNum(t.exit_price, priceDigits(t.exit_price))}
              </td>
              <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-zinc-300">
                {fmtNum(t.size, 2)}
              </td>
              <td className="px-3 py-2 text-right">
                <ProfitCell value={t.pnl} />
              </td>
              <td className="px-3 py-2 text-right">
                <ProfitCell value={t.pnl_pct} digits={2} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* JSON editor / empty state                                           */
/* ------------------------------------------------------------------ */

export function JsonEditor({
  value,
  onChange,
  rows = 8,
  placeholder,
  className,
}: {
  value: string;
  onChange: (v: string) => void;
  rows?: number;
  placeholder?: string;
  className?: string;
}) {
  const [err, setErr] = useState<string | null>(null);
  const format = () => {
    try {
      onChange(JSON.stringify(JSON.parse(value), null, 2));
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Invalid JSON");
    }
  };
  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-zinc-500">JSON</span>
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="h-6 border-zinc-700 px-2 text-xs"
          onClick={format}
        >
          <Braces className="mr-1 h-3 w-3" /> Format
        </Button>
      </div>
      <Textarea
        value={value}
        rows={rows}
        placeholder={placeholder}
        spellCheck={false}
        onChange={(e) => {
          onChange(e.target.value);
          setErr(null);
        }}
        className={cn(
          "font-mono text-xs",
          err ? "border-red-500/60 focus-visible:ring-red-500/20" : ""
        )}
      />
      {err && <p className="text-xs text-red-400">{err}</p>}
    </div>
  );
}

export function EmptyState({
  title,
  hint,
  icon,
}: {
  title: string;
  hint?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-zinc-800 bg-zinc-900/40 p-8 text-center">
      {icon && <div className="mb-2 text-zinc-600">{icon}</div>}
      <p className="text-sm font-medium text-zinc-300">{title}</p>
      {hint && <p className="mt-1 text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}
