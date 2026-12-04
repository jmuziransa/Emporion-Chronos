"use client";

/**
 * v3.1 UI kit — terminal-grade primitives (design-skill pass).
 *
 * Built on the globals.css tokens: every number is .tnum (tabular), every
 * spacing value sits on the 4px grid, radii are 8/10px, and status colors
 * come from the semantic --status-* palette (never raw Tailwind zinc).
 */
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

/* ----------------------------------------------------------- status */
export type StatusTone = "up" | "down" | "warn" | "info" | "neutral";

export function StatusDot({
  tone = "neutral",
  pulse = false,
  label,
}: {
  tone?: StatusTone;
  pulse?: boolean;
  label?: string;
}) {
  const color = tone === "up" ? "bg-up" : tone === "down" ? "bg-down"
    : tone === "warn" ? "bg-warn" : tone === "info" ? "bg-info" : "bg-muted-foreground/50";
  return (
    <span className="inline-flex items-center gap-2" role="img"
          aria-label={label ?? tone}>
      <span className={cn("h-1.5 w-1.5 rounded-full", color,
        pulse && tone === "up" && "animate-pulse")} />
      {label && <span className="text-xs text-muted-foreground">{label}</span>}
    </span>
  );
}

/* ----------------------------------------------------------- panel */
export function Panel({
  title, kicker, actions, children, className, pad = true,
}: {
  title?: ReactNode;
  kicker?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  pad?: boolean;
}) {
  return (
    <section className={cn(
      "rounded-xl border border-border bg-card shadow-[inset_0_1px_0_0_oklch(1_0_0/3%)]",
      className)}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 border-b border-border px-4 py-3">
          <div className="min-w-0">
            {kicker && <div className="stat-label mb-1">{kicker}</div>}
            <h3 className="truncate text-sm font-semibold text-foreground">{title}</h3>
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={pad ? "p-4" : undefined}>{children}</div>
    </section>
  );
}

/* ----------------------------------------------------------- sparkline */
export function Sparkline({
  points, width = 96, height = 28, tone = "neutral", className,
}: {
  points: number[];
  width?: number;
  height?: number;
  tone?: StatusTone;
  className?: string;
}) {
  if (!points || points.length < 2) return null;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min || 1;
  const step = width / (points.length - 1);
  const y = (v: number) => height - 2 - ((v - min) / span) * (height - 4);
  const d = points.map((p, i) => `${i ? "L" : "M"}${(i * step).toFixed(1)},${y(p).toFixed(1)}`).join(" ");
  const stroke = tone === "up" ? "var(--status-up)" : tone === "down" ? "var(--status-down)"
    : tone === "warn" ? "var(--status-warn)" : tone === "info" ? "var(--status-info)"
    : "var(--muted-foreground)";
  const gid = `spark-${tone}`;
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={className}
         role="img" aria-label="trend">
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity={0.25} />
          <stop offset="100%" stopColor={stroke} stopOpacity={0.02} />
        </linearGradient>
      </defs>
      <path d={`${d} L${width},${height} L0,${height} Z`} fill={`url(#${gid})`} stroke="none" />
      <path d={d} fill="none" stroke={stroke} strokeWidth={1.5} strokeLinecap="round" />
    </svg>
  );
}

/* ----------------------------------------------------------- stat strip */
export interface StatItem {
  label: string;
  value: string;
  tone?: StatusTone;
  sub?: string;
  spark?: number[];
}

/** Dense terminal metrics band — Bloomberg-style: label over tabular value. */
export function StatStrip({ items, className }: { items: StatItem[]; className?: string }) {
  return (
    <dl className={cn(
      "grid grid-cols-2 divide-border sm:grid-cols-3 lg:grid-cols-6",
      "overflow-hidden rounded-xl border border-border bg-card",
      "lg:divide-x", className)}>
      {items.map((m, i) => (
        <div key={m.label} className={cn(
          "flex flex-col justify-between gap-1.5 px-4 py-3",
          i >= 2 && "border-t border-border sm:border-t-0",
          i >= 3 && "lg:border-t-0")}>
          <dt className="stat-label">{m.label}</dt>
          <dd className="flex items-end justify-between gap-2">
            <span className={cn("stat-value tnum",
              m.tone === "up" && "text-up",
              m.tone === "down" && "text-down",
              m.tone === "warn" && "text-warn",
              m.tone === "info" && "text-info")}>
              {m.value}
            </span>
            {m.spark && <Sparkline points={m.spark} tone={m.tone ?? "neutral"} className="shrink-0 opacity-80" />}
          </dd>
          {m.sub && <p className="text-[11px] leading-4 text-muted-foreground">{m.sub}</p>}
        </div>
      ))}
    </dl>
  );
}

/* ----------------------------------------------------------- page head */
export function PageHeader({
  kicker, title, sub, actions,
}: {
  kicker: string;
  title: string;
  sub?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="mb-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <p className="stat-label mb-1.5 text-warn">{kicker}</p>
          <h1 className="text-2xl font-semibold leading-tight tracking-tight text-foreground">
            {title}
          </h1>
          {sub && <p className="mt-1.5 max-w-2xl text-sm leading-5 text-muted-foreground">{sub}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      <div className="mt-4 rule-top" />
    </header>
  );
}

/* ----------------------------------------------------------- skeletons */
export function SkeletonRow({ cols = 4 }: { cols?: number }) {
  return (
    <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
      {Array.from({ length: cols }).map((_, i) => (
        <div key={i} className="h-16 animate-pulse rounded-lg border border-border bg-card/60" />
      ))}
    </div>
  );
}
