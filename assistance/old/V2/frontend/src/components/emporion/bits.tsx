"use client";

import { cn } from "@/lib/utils";
import { fmtNum, fmtPct } from "@/lib/api";

export function StatCard({
  label,
  value,
  sub,
  tone = "neutral",
  icon,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "neutral" | "up" | "down";
  icon?: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border bg-card/60 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</span>
        {icon && <span className="text-muted-foreground">{icon}</span>}
      </div>
      <div
        className={cn(
          "mt-2 font-mono text-2xl font-semibold tabular-nums",
          tone === "up" && "text-up",
          tone === "down" && "text-down",
          tone === "neutral" && "text-foreground"
        )}
      >
        {value}
      </div>
      {sub && <div className="mt-1 text-xs text-muted-foreground">{sub}</div>}
    </div>
  );
}

export function PctBadge({ value }: { value: number }) {
  const up = value >= 0;
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md px-1.5 py-0.5 font-mono text-xs font-medium tabular-nums",
        up ? "bg-up-soft text-up" : "bg-down-soft text-down"
      )}
    >
      {up ? "▲" : "▼"} {fmtPct(value)}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    active: "bg-up-soft text-up border-up/30",
    connected: "bg-up-soft text-up border-up/30",
    confirmed: "bg-up-soft text-up border-up/30",
    filled: "bg-up-soft text-up border-up/30",
    ok: "bg-up-soft text-up border-up/30",
    paused: "bg-warn-soft text-warn border-warn/30",
    pending: "bg-warn-soft text-warn border-warn/30",
    sent: "bg-warn-soft text-warn border-warn/30",
    planned: "bg-zinc-500/10 text-muted-foreground border-zinc-500/30",
    skipped: "bg-zinc-500/10 text-muted-foreground border-zinc-500/30",
    error: "bg-down-soft text-down border-down/30",
    failed: "bg-down-soft text-down border-down/30",
    rejected: "bg-down-soft text-down border-down/30",
    closed: "bg-zinc-500/10 text-muted-foreground border-zinc-500/30",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize",
        map[status] || "bg-zinc-500/10 text-muted-foreground border-zinc-500/30"
      )}
    >
      {status}
    </span>
  );
}

export function PlatformBadge({ platform }: { platform: string }) {
  const shown =
    platform === "paper"
      ? "paper"
      : platform === "mt5"
        ? "MT5"
        : platform === "tradelocker"
          ? "TradeLocker"
          : platform === "matchtrader"
            ? "Match-Trader"
            : platform;
  return (
    <span className="inline-flex items-center rounded-md border border-warn/30 bg-warn-soft px-2 py-0.5 text-xs font-semibold uppercase tracking-wide text-warn">
      {shown}
    </span>
  );
}

export function SideTag({ side }: { side: string }) {
  const buy = side === "buy";
  return (
    <span
      className={cn(
        "inline-flex w-12 items-center justify-center rounded-md px-1.5 py-0.5 text-xs font-bold uppercase",
        buy ? "bg-up-soft text-up" : "bg-down-soft text-down"
      )}
    >
      {side}
    </span>
  );
}

export function ProfitCell({ value, digits = 2 }: { value: number | null; digits?: number }) {
  const v = Number(value ?? 0);
  return (
    <span
      className={cn(
        "font-mono tabular-nums",
        v > 0 ? "text-up" : v < 0 ? "text-down" : "text-muted-foreground"
      )}
    >
      {v > 0 ? "+" : ""}
      {fmtNum(v, digits)}
    </span>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-card/40 p-8 text-center">
      <p className="text-sm font-medium text-foreground/80">{title}</p>
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-9 animate-pulse rounded-md bg-accent/60" />
      ))}
    </div>
  );
}
