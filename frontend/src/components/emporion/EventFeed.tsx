"use client";

import { useEffect } from "react";
import { api, fmtTime } from "@/lib/api";
import { useSession } from "@/lib/store";
import { cn } from "@/lib/utils";
import { ScrollArea } from "@/components/ui/scroll-area";

const TYPE_TONE: Record<string, string> = {
  "order.submitted": "text-zinc-300",
  "order.filled": "text-emerald-400",
  "order.rejected": "text-red-400",
  "position.opened": "text-emerald-400",
  "position.closed": "text-zinc-300",
  "position.modified": "text-zinc-400",
  "position.reversed": "text-amber-400",
  "copy.confirmed": "text-emerald-400",
  "copy.sent": "text-amber-400",
  "copy.failed": "text-red-400",
  "copy.skipped": "text-zinc-500",
  "copy.closed": "text-zinc-300",
  "equity_guard.triggered": "text-red-400 font-semibold",
  "engine.kill_switch": "text-red-400 font-semibold",
  "account.bound": "text-amber-400",
  "account.synced": "text-zinc-500",
  "copier.created": "text-amber-400",
  "copier.active": "text-emerald-400",
  "copier.paused": "text-amber-400",
};

function describe(evt: { type: string; payload: Record<string, unknown> }): string {
  const p = evt.payload || {};
  const sym = p.symbol ? ` ${p.symbol}` : "";
  const side = p.side ? ` ${p.side}` : "";
  const vol = p.volume ? ` ${p.volume}` : "";
  switch (evt.type) {
    case "order.submitted":
      return `Order${sym}${side}${vol} submitted`;
    case "order.rejected":
      return `Order${sym}${side} rejected — ${p.reason || "unknown"}`;
    case "position.opened":
      return `Position opened${sym}${side}${vol}`;
    case "position.closed":
      return `Position closed${sym} — P/L ${p.realized ?? 0}`;
    case "copy.confirmed":
      return `Copied${sym}${side}${vol} to follower`;
    case "copy.failed":
      return `Copy failed${sym} — ${p.detail || ""}`;
    case "copy.skipped":
      return `Copy skipped${sym} — ${p.reason || ""}`;
    case "copy.closed":
      return `Master closed${sym} → follower leg closed`;
    case "equity_guard.triggered":
      return `EQUITY GUARD — ${p.breach} (${p.action})`;
    case "engine.kill_switch":
      return `Kill switch ${p.enabled ? "ENGAGED" : "released"}`;
    case "account.bound":
      return `Account bound: ${p.label} (${p.platform})`;
    case "account.synced":
      return `Account synced — equity ${p.equity}`;
    case "copier.created":
      return `Copier created: ${p.name}`;
    case "copier.active":
      return `Copier resumed`;
    case "copier.paused":
      return `Copier paused`;
    case "user.registered":
      return `Welcome aboard`;
    default:
      return evt.type;
  }
}

export function EventFeed({ height = "h-80" }: { height?: string }) {
  const { events, lastEventId, pushEvents, user } = useSession();

  useEffect(() => {
    if (!user) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;

    const poll = async () => {
      try {
        const res = await api.get<{ events: Array<{ id: number; type: string; payload: Record<string, unknown>; created_at: string }> }>(
          `events/recent?since_id=${lastEventId}&limit=50`
        );
        if (alive && res.ok && res.data.events?.length) {
          pushEvents(res.data.events.reverse().map((e) => ({ ...e, payload: e.payload || {} })));
        }
      } catch {
        /* transient */
      }
      if (alive) timer = setTimeout(poll, 2500);
    };
    poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [user, lastEventId, pushEvents]);

  return (
    <ScrollArea className={cn(height, "rounded-xl border border-zinc-800 bg-zinc-900/60")}>
      <div className="divide-y divide-zinc-800/60">
        {events.length === 0 && (
          <div className="p-6 text-center text-xs text-zinc-500">
            Waiting for live events… (trades, copies, guards)
          </div>
        )}
        {events.map((e) => (
          <div key={e.id} className="flex items-start gap-3 px-4 py-2.5">
            <span className="mt-0.5 font-mono text-[10px] text-zinc-600">{fmtTime(e.created_at)}</span>
            <span className={cn("text-xs leading-5", TYPE_TONE[e.type] || "text-zinc-300")}>
              {describe(e)}
            </span>
          </div>
        ))}
      </div>
    </ScrollArea>
  );
}
