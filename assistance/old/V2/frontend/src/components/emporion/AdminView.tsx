"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { StatusBadge, SkeletonRows } from "./bits";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { ShieldAlert, Users, Gauge, Copy } from "lucide-react";

interface AdminStats {
  users: number;
  accounts: number;
  accounts_by_platform: Record<string, number>;
  copiers: number;
  active_copiers: number;
  orders: number;
  positions_open: number;
  copy_links: number;
  engine: {
    running: boolean;
    cycles: number;
    last_error: string | null;
    kill_switch: boolean;
    interval_sec: number;
  };
}

export function AdminView() {
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [users, setUsers] = useState<Array<{ id: string; email: string; role: string; is_active: number; created_at: string }>>([]);
  const [copiers, setCopiers] = useState<Array<{ id: string; name: string; status: string; owner: string; master_label: string }>>([]);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [st, us, cp] = await Promise.all([
      api.get<AdminStats>("admin/stats"),
      api.get<{ users: typeof users }>("admin/users"),
      api.get<{ copiers: typeof copiers }>("admin/copiers"),
    ]);
    if (st.ok) setStats(st.data);
    if (us.ok) setUsers(us.data.users);
    if (cp.ok) setCopiers(cp.data.copiers);
  };
  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    const t = setInterval(load, 5000);
    return () => {
      clearTimeout(initial);
      clearInterval(t);
    };
  }, []);

  const toggleKill = async (on: boolean) => {
    setBusy(true);
    const res = await api.post("admin/kill-switch", { enabled: on });
    setBusy(false);
    if (res.ok) {
      toast[on ? "warning" : "success"](on ? "KILL SWITCH ENGAGED — all new orders blocked" : "Kill switch released — trading resumed");
      load();
    } else {
      toast.error("Failed to toggle kill switch");
    }
  };

  if (!stats) return <SkeletonRows rows={5} />;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Admin</h2>
        <p className="text-sm text-muted-foreground">Platform control — kill switch, users, copiers, engine health.</p>
      </div>

      {/* kill switch */}
      <div className={`rounded-xl border p-5 ${stats.engine.kill_switch ? "border-red-500/40 bg-red-500/5" : "border-border bg-card/60"}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <ShieldAlert className={`h-6 w-6 ${stats.engine.kill_switch ? "text-down" : "text-muted-foreground"}`} />
            <div>
              <div className="font-semibold text-foreground">Global Kill Switch</div>
              <p className="text-xs text-muted-foreground">
                Blocks every new order platform-wide (manual + copier). Open positions are untouched.
              </p>
            </div>
          </div>
          <Switch checked={stats.engine.kill_switch} onCheckedChange={toggleKill} disabled={busy} />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { icon: <Users className="h-4 w-4" />, label: "Users", value: stats.users },
          { icon: <Gauge className="h-4 w-4" />, label: "Accounts", value: stats.accounts, sub: Object.entries(stats.accounts_by_platform).map(([k, v]) => `${k}:${v}`).join(" · ") },
          { icon: <Copy className="h-4 w-4" />, label: "Copiers", value: stats.copiers, sub: `${stats.active_copiers} active` },
          { icon: <Gauge className="h-4 w-4" />, label: "Engine Cycles", value: stats.engine.cycles, sub: `every ${stats.engine.interval_sec}s · ${stats.engine.running ? "running" : "stopped"}` },
        ].map((s, i) => (
          <div key={i} className="rounded-xl border border-border bg-card/60 p-4">
            <div className="flex items-center justify-between text-xs uppercase tracking-wider text-muted-foreground">
              {s.label}
              <span className="text-muted-foreground">{s.icon}</span>
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold text-foreground">{s.value}</div>
            {s.sub && <div className="mt-1 truncate text-xs text-muted-foreground">{s.sub}</div>}
          </div>
        ))}
      </div>

      {stats.engine.last_error && (
        <div className="rounded-xl border border-down/30 bg-red-500/5 p-4 text-xs text-red-300">
          Last engine error: {stats.engine.last_error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-border">
        <table className="w-full bg-card/60 text-sm">
          <thead>
            <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
              <th className="px-3 py-2.5">User</th>
              <th className="px-3 py-2.5">Role</th>
              <th className="px-3 py-2.5">Status</th>
              <th className="px-3 py-2.5">Joined</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60">
            {users.map((u) => (
              <tr key={u.id} className="text-foreground/80">
                <td className="px-3 py-2.5 text-foreground">{u.email}</td>
                <td className="px-3 py-2.5">
                  <span className="rounded border border-warn/30 bg-warn-soft px-1.5 py-0.5 text-xs font-medium uppercase text-warn">
                    {u.role}
                  </span>
                </td>
                <td className="px-3 py-2.5">
                  <StatusBadge status={u.is_active ? "active" : "error"} />
                </td>
                <td className="px-3 py-2.5 font-mono text-xs text-muted-foreground">{new Date(u.created_at).toLocaleDateString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="overflow-hidden rounded-xl border border-border">
        <div className="border-b border-border bg-card/60 px-3 py-2 text-xs uppercase tracking-wide text-muted-foreground">
          All Copiers ({copiers.length})
        </div>
        <table className="w-full bg-card/60 text-sm">
          <tbody className="divide-y divide-border/60">
            {copiers.map((c) => (
              <tr key={c.id} className="text-foreground/80">
                <td className="px-3 py-2.5 font-medium text-foreground">{c.name}</td>
                <td className="px-3 py-2.5 text-xs text-muted-foreground">{c.owner}</td>
                <td className="px-3 py-2.5 text-xs text-muted-foreground">master: {c.master_label}</td>
                <td className="px-3 py-2.5 text-right"><StatusBadge status={c.status} /></td>
              </tr>
            ))}
            {copiers.length === 0 && (
              <tr>
                <td className="px-3 py-4 text-center text-sm text-muted-foreground">No copiers on the platform</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
