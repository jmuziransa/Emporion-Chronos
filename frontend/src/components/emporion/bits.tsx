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
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-zinc-500">{label}</span>
        {icon && <span className="text-zinc-500">{icon}</span>}
      </div>
      <div
        className={cn(
          "mt-2 font-mono text-2xl font-semibold tabular-nums",
          tone === "up" && "text-emerald-400",
          tone === "down" && "text-red-400",
          tone === "neutral" && "text-zinc-100"
        )}
      >
        {value}
      </div>
      {sub && <div className="mt-1 text-xs text-zinc-500">{sub}</div>}
    </div>
  );
}

export function PctBadge({ value }: { value: number }) {
  const up = value >= 0;
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md px-1.5 py-0.5 font-mono text-xs font-medium tabular-nums",
        up ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400"
      )}
    >
      {up ? "▲" : "▼"} {fmtPct(value)}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    active: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
    connected: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
    confirmed: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
    filled: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
    ok: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
    paused: "bg-amber-500/10 text-amber-400 border-amber-500/30",
    pending: "bg-amber-500/10 text-amber-400 border-amber-500/30",
    sent: "bg-amber-500/10 text-amber-400 border-amber-500/30",
    planned: "bg-zinc-500/10 text-zinc-400 border-zinc-500/30",
    skipped: "bg-zinc-500/10 text-zinc-400 border-zinc-500/30",
    error: "bg-red-500/10 text-red-400 border-red-500/30",
    failed: "bg-red-500/10 text-red-400 border-red-500/30",
    rejected: "bg-red-500/10 text-red-400 border-red-500/30",
    closed: "bg-zinc-500/10 text-zinc-400 border-zinc-500/30",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize",
        map[status] || "bg-zinc-500/10 text-zinc-400 border-zinc-500/30"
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
    <span className="inline-flex items-center rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-xs font-semibold uppercase tracking-wide text-amber-400">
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
        buy ? "bg-emerald-500/15 text-emerald-400" : "bg-red-500/15 text-red-400"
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
        v > 0 ? "text-emerald-400" : v < 0 ? "text-red-400" : "text-zinc-400"
      )}
    >
      {v > 0 ? "+" : ""}
      {fmtNum(v, digits)}
    </span>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-zinc-800 bg-zinc-900/40 p-8 text-center">
      <p className="text-sm font-medium text-zinc-300">{title}</p>
      {hint && <p className="mt-1 text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-9 animate-pulse rounded-md bg-zinc-800/60" />
      ))}
    </div>
  );
}
