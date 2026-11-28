"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { BrokerAccount, Copier, CopierLogEntry, RiskType } from "@/lib/types";
import { RISK_TYPES } from "@/lib/types";
import { StatusBadge, PlatformBadge, EmptyState, SkeletonRows } from "./bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import { Copy, Pause, Play, ScrollText, Plus, Trash2, Zap } from "lucide-react";

const BLANK = {
  name: "",
  master_account_id: "",
  risk_type: "lot_multiplier" as RiskType,
  multiplier: "1.0",
  lot: "0.10",
  balance_per_lot: "10000",
  risk_percent: "1.0",
  followers: [] as string[],
  copy_sl: true,
  copy_tp: true,
  copy_pending: false,
  reverse_mode: false,
  min_lot: "0.01",
  max_lot: "50",
  max_deviation: "20",
  filter_mode: "all",
  filter_list: "",
  symbol_map_json: "{}",
  hours_json: "[]",
  custom_comment: "",
  copy_expiry_min: "0",
  strict_close: true,
  guard_enabled: false,
  guard_min_equity: "0",
  guard_max_daily_loss: "0",
  guard_action: "close_all_and_pause",
};

export function CopiersView() {
  const [copiers, setCopiers] = useState<Copier[] | null>(null);
  const [accounts, setAccounts] = useState<BrokerAccount[]>([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ ...BLANK });
  const [busy, setBusy] = useState(false);
  const [logsFor, setLogsFor] = useState<Copier | null>(null);
  const [logs, setLogs] = useState<CopierLogEntry[] | null>(null);

  const load = async () => {
    const [cp, ac] = await Promise.all([
      api.get<{ copiers: Copier[] }>("copiers"),
      api.get<{ accounts: BrokerAccount[] }>("accounts"),
    ]);
    if (cp.ok) setCopiers(cp.data.copiers);
    if (ac.ok) setAccounts(ac.data.accounts);
  };
  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    return () => clearTimeout(initial);
  }, []);

  const riskParams = useMemo(() => {
    switch (form.risk_type) {
      case "fixed_lot":
        return { lot: parseFloat(form.lot) || 0.1 };
      case "lot_multiplier":
        return { multiplier: parseFloat(form.multiplier) || 1 };
      case "fixed_balance_multiplier":
        return { balance_per_lot: parseFloat(form.balance_per_lot) || 10000 };
      case "risk_percent":
        return {
          risk_percent: parseFloat(form.risk_percent) || 1,
          on_missing_sl: "skip",
        };
      default:
        return {};
    }
  }, [form]);

  const create = async () => {
    if (!form.master_account_id || form.followers.length === 0) {
      toast.error("Pick a master and at least one follower");
      return;
    }
    let symbol_map: Record<string, string> = {};
    let hours: Array<Record<string, unknown>> = [];
    try {
      symbol_map = JSON.parse(form.symbol_map_json || "{}");
      hours = JSON.parse(form.hours_json || "[]");
    } catch {
      toast.error("Symbol map / trading hours must be valid JSON");
      return;
    }
    setBusy(true);
    const res = await api.post<{ copier?: Copier; detail?: string }>("copiers", {
      name: form.name || "My Copier",
      master_account_id: form.master_account_id,
      risk_type: form.risk_type,
      risk_params: riskParams,
      followers: form.followers.map((id) => ({ account_id: id })),
      copy_sl: form.copy_sl,
      copy_tp: form.copy_tp,
      copy_pending: form.copy_pending,
      reverse_mode: form.reverse_mode,
      min_lot: parseFloat(form.min_lot) || null,
      max_lot: parseFloat(form.max_lot) || null,
      max_deviation: parseFloat(form.max_deviation) || 20,
      symbol_map,
      symbol_filter: {
        mode: form.filter_mode,
        list: form.filter_list.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean),
      },
      trading_hours: hours,
      custom_comment: form.custom_comment || null,
      copy_expiry_min: parseInt(form.copy_expiry_min) || 0,
      strict_close: form.strict_close,
      copy_existing_on_create: false,
      equity_guard: form.guard_enabled
        ? {
            enabled: true,
            min_equity: parseFloat(form.guard_min_equity) || 0,
            max_daily_loss_pct: parseFloat(form.guard_max_daily_loss) || 0,
            action: form.guard_action,
          }
        : { enabled: false },
      start_active: true,
    });
    setBusy(false);
    if (res.ok && res.data.copier) {
      toast.success(`Copier "${res.data.copier.name}" is live`);
      setOpen(false);
      setForm({ ...BLANK });
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Failed to create copier");
    }
  };

  const toggleStatus = async (c: Copier) => {
    const next = c.status === "active" ? "paused" : "active";
    const res = await api.patch(`copiers/${c.id}`, { status: next });
    if (res.ok) {
      toast.success(next === "active" ? "Copier resumed" : "Copier paused");
      load();
    }
  };

  const copyExisting = async (c: Copier) => {
    const res = await api.post<{ cycle?: { opened: number } }>(`copiers/${c.id}/copy-existing`);
    if (res.ok) {
      toast.success(`Copy-existing run — ${res.data.cycle?.opened ?? 0} legs opened`);
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Copy-existing failed");
    }
  };

  const remove = async (c: Copier) => {
    const res = await api.del(`copiers/${c.id}`);
    if (res.ok) {
      toast.success("Copier deleted");
      load();
    }
  };

  const openLogs = async (c: Copier) => {
    setLogsFor(c);
    setLogs(null);
    const res = await api.get<{ logs: CopierLogEntry[] }>(`copiers/${c.id}/logs`);
    if (res.ok) setLogs(res.data.logs);
  };

  const riskHint = RISK_TYPES.find((r) => r.value === form.risk_type)?.hint;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">Copiers</h2>
          <p className="text-sm text-zinc-500">
            One master → many followers. 5 risk types, filters, symbol mapping, equity protection.
          </p>
        </div>
        <Button onClick={() => setOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
          <Plus className="mr-1 h-4 w-4" /> New Copier
        </Button>
      </div>

      {copiers === null ? (
        <SkeletonRows rows={3} />
      ) : copiers.length === 0 ? (
        <EmptyState title="No copiers yet" hint="Create one: pick a master, add followers, choose a risk type" />
      ) : (
        <div className="space-y-3">
          {copiers.map((c) => (
            <div key={c.id} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-zinc-100">{c.name}</span>
                    <StatusBadge status={c.status} />
                    {c.group_id && (
                      <span className="rounded-md border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-400">
                        group
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-sm text-zinc-500">
                    Master <span className="text-zinc-300">{c.master_label}</span> ({c.master_platform}) →{" "}
                    {c.followers.length} follower{c.followers.length === 1 ? "" : "s"} ·{" "}
                    {RISK_TYPES.find((r) => r.value === c.risk_type)?.label}
                    {c.reverse_mode && <span className="ml-1 text-amber-400">· REVERSE</span>}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {c.followers.map((f) => (
                      <span key={f.account_id} className="flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-950/60 px-2 py-0.5 text-xs text-zinc-400">
                        <PlatformBadge platform={f.platform} /> {f.label}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="mr-2 flex gap-3 text-center font-mono text-xs">
                    <div>
                      <div className="text-emerald-400">{c.stats?.confirmed ?? 0}</div>
                      <div className="text-zinc-600">copied</div>
                    </div>
                    <div>
                      <div className="text-amber-400">{c.stats?.sent ?? 0}</div>
                      <div className="text-zinc-600">sent</div>
                    </div>
                    <div>
                      <div className="text-red-400">{c.stats?.failed ?? 0}</div>
                      <div className="text-zinc-600">failed</div>
                    </div>
                  </div>
                  <Button size="sm" variant="outline" className="border-zinc-800" onClick={() => toggleStatus(c)}>
                    {c.status === "active" ? <Pause className="mr-1 h-3.5 w-3.5" /> : <Play className="mr-1 h-3.5 w-3.5" />}
                    {c.status === "active" ? "Pause" : "Resume"}
                  </Button>
                  <Button size="sm" variant="outline" className="border-zinc-800" onClick={() => copyExisting(c)} title="Copy master's open trades now">
                    <Zap className="mr-1 h-3.5 w-3.5" /> Copy existing
                  </Button>
                  <Button size="sm" variant="outline" className="border-zinc-800" onClick={() => openLogs(c)}>
                    <ScrollText className="mr-1 h-3.5 w-3.5" /> Logs
                  </Button>
                  <Button size="sm" variant="ghost" className="text-zinc-500 hover:text-red-400" onClick={() => remove(c)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
              {c.equity_guard?.enabled && (
                <div className="mt-3 rounded-lg border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 text-xs text-emerald-300/80">
                  Equity protection ON — floor {c.equity_guard.min_equity ?? "—"}, max daily loss{" "}
                  {c.equity_guard.max_daily_loss_pct ?? "—"}%, action: {c.equity_guard.action}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* ---------- create dialog ---------- */}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[85vh] overflow-y-auto border-zinc-800 bg-zinc-950 sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="text-zinc-100">New Copier</DialogTitle>
            <DialogDescription className="text-zinc-500">
              Configure how trades flow from the master to every follower.
            </DialogDescription>
          </DialogHeader>

          <Tabs defaultValue="basic" className="w-full">
            <TabsList className="bg-zinc-900">
              <TabsTrigger value="basic" className="data-[state=active]:bg-amber-500/15 data-[state=active]:text-amber-300">Basic</TabsTrigger>
              <TabsTrigger value="risk" className="data-[state=active]:bg-amber-500/15 data-[state=active]:text-amber-300">Risk & Sizing</TabsTrigger>
              <TabsTrigger value="filters" className="data-[state=active]:bg-amber-500/15 data-[state=active]:text-amber-300">Filters & Mapping</TabsTrigger>
              <TabsTrigger value="guard" className="data-[state=active]:bg-amber-500/15 data-[state=active]:text-amber-300">Protection</TabsTrigger>
            </TabsList>

            <TabsContent value="basic" className="mt-4 space-y-4">
              <div className="space-y-2">
                <Label className="text-zinc-300">Copier name</Label>
                <Input className="border-zinc-800 bg-zinc-900" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Main Copier" />
              </div>
              <div className="space-y-2">
                <Label className="text-zinc-300">Master account (source of trades)</Label>
                <Select value={form.master_account_id} onValueChange={(v) => setForm({ ...form, master_account_id: v })}>
                  <SelectTrigger className="border-zinc-800 bg-zinc-900">
                    <SelectValue placeholder="Choose master…" />
                  </SelectTrigger>
                  <SelectContent className="border-zinc-800 bg-zinc-950">
                    {accounts.map((a) => (
                      <SelectItem key={a.id} value={a.id}>
                        {a.label} ({a.platform})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label className="text-zinc-300">Follower accounts (receive copies)</Label>
                <div className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
                  {accounts.filter((a) => a.id !== form.master_account_id).length === 0 && (
                    <p className="text-xs text-zinc-500">Bind more accounts to add followers.</p>
                  )}
                  {accounts
                    .filter((a) => a.id !== form.master_account_id)
                    .map((a) => (
                      <label key={a.id} className="flex cursor-pointer items-center gap-2 text-sm text-zinc-300">
                        <Checkbox
                          checked={form.followers.includes(a.id)}
                          onCheckedChange={(chk) =>
                            setForm({
                              ...form,
                              followers: chk
                                ? [...form.followers, a.id]
                                : form.followers.filter((x) => x !== a.id),
                            })
                          }
                        />
                        {a.label} <span className="text-xs text-zinc-500">({a.platform} · equity {a.equity.toFixed(0)})</span>
                      </label>
                    ))}
                </div>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2.5">
                <span className="text-sm text-zinc-300">Reverse mode <span className="text-zinc-500">(copy buy as sell)</span></span>
                <Switch checked={form.reverse_mode} onCheckedChange={(v) => setForm({ ...form, reverse_mode: v })} />
              </div>
            </TabsContent>

            <TabsContent value="risk" className="mt-4 space-y-4">
              <div className="space-y-2">
                <Label className="text-zinc-300">Risk type</Label>
                <Select value={form.risk_type} onValueChange={(v) => setForm({ ...form, risk_type: v as RiskType })}>
                  <SelectTrigger className="border-zinc-800 bg-zinc-900">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-zinc-800 bg-zinc-950">
                    {RISK_TYPES.map((r) => (
                      <SelectItem key={r.value} value={r.value}>
                        {r.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <p className="text-xs text-zinc-500">{riskHint}</p>
              </div>
              {form.risk_type === "fixed_lot" && (
                <div className="space-y-2">
                  <Label className="text-zinc-300">Fixed lot</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" step="0.01" value={form.lot} onChange={(e) => setForm({ ...form, lot: e.target.value })} />
                </div>
              )}
              {form.risk_type === "lot_multiplier" && (
                <div className="space-y-2">
                  <Label className="text-zinc-300">Multiplier (1.0 = 100%, 0.5 = 50%)</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" step="0.05" value={form.multiplier} onChange={(e) => setForm({ ...form, multiplier: e.target.value })} />
                </div>
              )}
              {form.risk_type === "fixed_balance_multiplier" && (
                <div className="space-y-2">
                  <Label className="text-zinc-300">Balance per 1.0 lot</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" value={form.balance_per_lot} onChange={(e) => setForm({ ...form, balance_per_lot: e.target.value })} />
                </div>
              )}
              {form.risk_type === "risk_percent" && (
                <div className="space-y-2">
                  <Label className="text-zinc-300">Risk % of follower equity (needs master SL)</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" step="0.25" value={form.risk_percent} onChange={(e) => setForm({ ...form, risk_percent: e.target.value })} />
                </div>
              )}
              <div className="grid grid-cols-3 gap-3">
                <div className="space-y-2">
                  <Label className="text-zinc-300">Min lot</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" step="0.01" value={form.min_lot} onChange={(e) => setForm({ ...form, min_lot: e.target.value })} />
                </div>
                <div className="space-y-2">
                  <Label className="text-zinc-300">Max lot</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" value={form.max_lot} onChange={(e) => setForm({ ...form, max_lot: e.target.value })} />
                </div>
                <div className="space-y-2">
                  <Label className="text-zinc-300">Max deviation</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" value={form.max_deviation} onChange={(e) => setForm({ ...form, max_deviation: e.target.value })} />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {[
                  ["copy_sl", "Copy Stop-Loss"],
                  ["copy_tp", "Copy Take-Profit"],
                  ["copy_pending", "Copy pending orders"],
                ].map(([key, label]) => (
                  <div key={key} className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2.5">
                    <span className="text-xs text-zinc-300">{label}</span>
                    <Switch
                      checked={Boolean(form[key as keyof typeof form])}
                      onCheckedChange={(v) => setForm({ ...form, [key]: v })}
                    />
                  </div>
                ))}
              </div>
            </TabsContent>

            <TabsContent value="filters" className="mt-4 space-y-4">
              <div className="space-y-2">
                <Label className="text-zinc-300">Symbol filter</Label>
                <Select value={form.filter_mode} onValueChange={(v) => setForm({ ...form, filter_mode: v })}>
                  <SelectTrigger className="border-zinc-800 bg-zinc-900">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-zinc-800 bg-zinc-950">
                    <SelectItem value="all">Copy all symbols</SelectItem>
                    <SelectItem value="include">Only listed symbols</SelectItem>
                    <SelectItem value="exclude">Exclude listed symbols</SelectItem>
                  </SelectContent>
                </Select>
                {form.filter_mode !== "all" && (
                  <Input
                    className="border-zinc-800 bg-zinc-900"
                    placeholder="EURUSD, XAUUSD, BTCUSD"
                    value={form.filter_list}
                    onChange={(e) => setForm({ ...form, filter_list: e.target.value })}
                  />
                )}
              </div>
              <div className="space-y-2">
                <Label className="text-zinc-300">Symbol mapping (JSON)</Label>
                <Textarea
                  className="border-zinc-800 bg-zinc-900 font-mono text-xs"
                  rows={3}
                  placeholder={'{"EURUSD.a": "EURUSD", "GOLD": "XAUUSD"}'}
                  value={form.symbol_map_json}
                  onChange={(e) => setForm({ ...form, symbol_map_json: e.target.value })}
                />
                <p className="text-xs text-zinc-500">Matching symbols sync automatically; map only the mismatches.</p>
              </div>
              <div className="space-y-2">
                <Label className="text-zinc-300">Trading hours — UTC (JSON)</Label>
                <Textarea
                  className="border-zinc-800 bg-zinc-900 font-mono text-xs"
                  rows={3}
                  placeholder='[{"days":[0,1,2,3,4],"from":"07:00","to":"20:00"}]'
                  value={form.hours_json}
                  onChange={(e) => setForm({ ...form, hours_json: e.target.value })}
                />
                <p className="text-xs text-zinc-500">Empty = copy 24/7. days: Mon=0 … Sun=6.</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label className="text-zinc-300">Custom comment</Label>
                  <Input className="border-zinc-800 bg-zinc-900" value={form.custom_comment} onChange={(e) => setForm({ ...form, custom_comment: e.target.value })} placeholder="EC-main" />
                </div>
                <div className="space-y-2">
                  <Label className="text-zinc-300">Copy expiry (minutes, 0 = off)</Label>
                  <Input className="border-zinc-800 bg-zinc-900" type="number" value={form.copy_expiry_min} onChange={(e) => setForm({ ...form, copy_expiry_min: e.target.value })} />
                </div>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2.5">
                <span className="text-sm text-zinc-300">Strict close <span className="text-zinc-500">(always close follower legs when master closes)</span></span>
                <Switch checked={form.strict_close} onCheckedChange={(v) => setForm({ ...form, strict_close: v })} />
              </div>
            </TabsContent>

            <TabsContent value="guard" className="mt-4 space-y-4">
              <div className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2.5">
                <div>
                  <span className="text-sm text-zinc-300">Equity Protection</span>
                  <p className="text-xs text-zinc-500">24/7 monitoring of every follower account</p>
                </div>
                <Switch checked={form.guard_enabled} onCheckedChange={(v) => setForm({ ...form, guard_enabled: v })} />
              </div>
              {form.guard_enabled && (
                <>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-2">
                      <Label className="text-zinc-300">Min equity floor (account currency)</Label>
                      <Input className="border-zinc-800 bg-zinc-900" type="number" value={form.guard_min_equity} onChange={(e) => setForm({ ...form, guard_min_equity: e.target.value })} />
                    </div>
                    <div className="space-y-2">
                      <Label className="text-zinc-300">Max daily loss %</Label>
                      <Input className="border-zinc-800 bg-zinc-900" type="number" value={form.guard_max_daily_loss} onChange={(e) => setForm({ ...form, guard_max_daily_loss: e.target.value })} />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label className="text-zinc-300">On breach</Label>
                    <Select value={form.guard_action} onValueChange={(v) => setForm({ ...form, guard_action: v })}>
                      <SelectTrigger className="border-zinc-800 bg-zinc-900">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent className="border-zinc-800 bg-zinc-950">
                        <SelectItem value="close_all_and_pause">Close all positions & pause copier</SelectItem>
                        <SelectItem value="close_all">Close all positions</SelectItem>
                        <SelectItem value="pause">Pause copier</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </>
              )}
            </TabsContent>
          </Tabs>

          <DialogFooter>
            <Button variant="outline" className="border-zinc-800" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={create} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
              <Copy className="mr-1 h-4 w-4" /> {busy ? "Creating…" : "Create & Activate"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ---------- logs dialog ---------- */}
      <Dialog open={!!logsFor} onOpenChange={(o) => !o && setLogsFor(null)}>
        <DialogContent className="max-h-[80vh] border-zinc-800 bg-zinc-950 sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="text-zinc-100">Copier Logs — {logsFor?.name}</DialogTitle>
            <DialogDescription className="text-zinc-500">
              Every copy action, skip reason and failure, newest first.
            </DialogDescription>
          </DialogHeader>
          <ScrollArea className="h-96 rounded-lg border border-zinc-800">
            <div className="divide-y divide-zinc-800/60">
              {logs === null && <div className="p-4 text-sm text-zinc-500">Loading…</div>}
              {logs?.length === 0 && <div className="p-4 text-sm text-zinc-500">No activity yet.</div>}
              {logs?.map((l) => (
                <div key={l.id} className="flex items-start gap-3 px-4 py-2.5">
                  <StatusBadge status={l.status} />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-zinc-300">{l.action}</div>
                    <div className="truncate text-xs text-zinc-500">{l.detail}</div>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] text-zinc-600">
                    {new Date(l.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </ScrollArea>
        </DialogContent>
      </Dialog>
    </div>
  );
}
