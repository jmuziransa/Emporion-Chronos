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
import { Copy, Eye, Pause, Play, ScrollText, Plus, Save, Timer, Trash2, Zap } from "lucide-react";
import type { CopierTemplate } from "@/lib/types";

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
  magic_mode: "all",
  magic_list: "",
  comment_mode: "all",
  comment_list: "",
  overrides_json: "{}",
  delay_min_sec: "0",
  delay_max_sec: "0",
};

export function CopiersView() {
  const [copiers, setCopiers] = useState<Copier[] | null>(null);
  const [accounts, setAccounts] = useState<BrokerAccount[]>([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ ...BLANK });
  const [busy, setBusy] = useState(false);
  const [logsFor, setLogsFor] = useState<Copier | null>(null);
  const [logs, setLogs] = useState<CopierLogEntry[] | null>(null);
  const [templates, setTemplates] = useState<CopierTemplate[]>([]);
  const [pauseFor, setPauseFor] = useState<Copier | null>(null);
  const [pauseMinutes, setPauseMinutes] = useState("30");

  const load = async () => {
    const [cp, ac, tpl] = await Promise.all([
      api.get<{ copiers: Copier[] }>("copiers"),
      api.get<{ accounts: BrokerAccount[] }>("accounts"),
      api.get<{ templates: CopierTemplate[] }>("copiers/templates"),
    ]);
    if (cp.ok) setCopiers(cp.data.copiers);
    if (ac.ok) setAccounts(ac.data.accounts);
    if (tpl.ok) setTemplates(tpl.data.templates);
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
    let symbol_overrides: Record<string, unknown> = {};
    try {
      symbol_map = JSON.parse(form.symbol_map_json || "{}");
      hours = JSON.parse(form.hours_json || "[]");
      symbol_overrides = JSON.parse(form.overrides_json || "{}");
    } catch {
      toast.error("Symbol map / trading hours / overrides must be valid JSON");
      return;
    }
    setBusy(true);
    const payload: Record<string, unknown> = {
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
      symbol_overrides,
      magic_filter: {
        mode: form.magic_mode,
        list: form.magic_list.split(",").map((s) => s.trim()).filter(Boolean),
      },
      comment_filter: {
        mode: form.comment_mode,
        list: form.comment_list.split(",").map((s) => s.trim()).filter(Boolean),
      },
      delay_min_sec: parseFloat(form.delay_min_sec) || 0,
      delay_max_sec: parseFloat(form.delay_max_sec) || 0,
      start_active: true,
    };
    const res = await api.post<{ copier?: Copier; detail?: string }>("copiers", payload);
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

  const setMonitor = async (c: Copier) => {
    const next = c.status === "monitor" ? "active" : "monitor";
    const res = await api.patch(`copiers/${c.id}`, { status: next });
    if (res.ok) {
      toast.success(next === "monitor"
        ? "Monitor-only: existing legs are still closed, no new copies"
        : "Copier fully active again");
      load();
    }
  };

  const quickPause = async (c: Copier, minutes: number) => {
    const res = await api.post(`copiers/${c.id}/pause`, { minutes });
    if (res.ok) {
      toast.success(`Paused for ${minutes} min — auto-resumes`);
      setPauseFor(null);
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Timed pause failed");
    }
  };

  const saveTemplate = async (c: Copier) => {
    const name = window.prompt("Template name", `${c.name} template`);
    if (!name) return;
    const res = await api.post(`copiers/templates/from-copier/${c.id}`, { name });
    if (res.ok) {
      toast.success(`Template "${name}" saved`);
      load();
    }
  };

  const applyTemplate = async (tplId: string) => {
    if (!form.master_account_id || form.followers.length === 0) {
      toast.error("Pick a master and followers first — the template only carries options");
      return;
    }
    const res = await api.post<{ copier?: Copier }>(`copiers/templates/${tplId}/create-copier`, {
      name: form.name || undefined,
      master_account_id: form.master_account_id,
      followers: form.followers.map((id) => ({ account_id: id })),
      start_active: true,
    });
    if (res.ok && res.data.copier) {
      toast.success(`Copier "${res.data.copier.name}" created from template`);
      setOpen(false);
      setForm({ ...BLANK });
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Template apply failed");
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
          <h2 className="text-lg font-semibold text-foreground">Copiers</h2>
          <p className="text-sm text-muted-foreground">
            One master → many followers. 5 risk types, filters, symbol mapping, equity protection.
          </p>
        </div>
        <Button onClick={() => setOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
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
            <div key={c.id} className="rounded-xl border border-border bg-card/60 p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-foreground">{c.name}</span>
                    <StatusBadge status={c.status} />
                    {c.group_id && (
                      <span className="rounded-md border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-400">
                        group
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-sm text-muted-foreground">
                    Master <span className="text-foreground/80">{c.master_label}</span> ({c.master_platform}) →{" "}
                    {c.followers.length} follower{c.followers.length === 1 ? "" : "s"} ·{" "}
                    {RISK_TYPES.find((r) => r.value === c.risk_type)?.label}
                    {c.reverse_mode && <span className="ml-1 text-warn">· REVERSE</span>}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {c.followers.map((f) => (
                      <span key={f.account_id} className="flex items-center gap-1 rounded-md border border-border bg-background/60 px-2 py-0.5 text-xs text-muted-foreground">
                        <PlatformBadge platform={f.platform} /> {f.label}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="mr-2 flex gap-3 text-center font-mono text-xs">
                    <div>
                      <div className="text-up">{c.stats?.confirmed ?? 0}</div>
                      <div className="text-muted-foreground/60">copied</div>
                    </div>
                    <div>
                      <div className="text-warn">{c.stats?.sent ?? 0}</div>
                      <div className="text-muted-foreground/60">sent</div>
                    </div>
                    <div>
                      <div className="text-down">{c.stats?.failed ?? 0}</div>
                      <div className="text-muted-foreground/60">failed</div>
                    </div>
                  </div>
                  <Button size="sm" variant="outline" className="border-border" onClick={() => toggleStatus(c)}>
                    {c.status === "active" ? <Pause className="mr-1 h-3.5 w-3.5" /> : <Play className="mr-1 h-3.5 w-3.5" />}
                    {c.status === "active" ? "Pause" : "Resume"}
                  </Button>
                  <Button size="sm" variant="outline"
                    className={c.status === "monitor" ? "border-sky-500/40 text-sky-300" : "border-border"}
                    onClick={() => setMonitor(c)}
                    title="Monitor existing: keep closing open legs, stop opening new copies">
                    <Eye className="mr-1 h-3.5 w-3.5" /> {c.status === "monitor" ? "Watching" : "Monitor only"}
                  </Button>
                  {c.status === "active" && (
                    <Button size="sm" variant="outline" className="border-border" onClick={() => { setPauseFor(c); setPauseMinutes("30"); }}
                      title="Timed pause with auto-resume">
                      <Timer className="mr-1 h-3.5 w-3.5" /> Quick pause
                    </Button>
                  )}
                  <Button size="sm" variant="outline" className="border-border" onClick={() => saveTemplate(c)} title="Save options as a reusable template">
                    <Save className="mr-1 h-3.5 w-3.5" /> Template
                  </Button>
                  <Button size="sm" variant="outline" className="border-border" onClick={() => copyExisting(c)} title="Copy master's open trades now">
                    <Zap className="mr-1 h-3.5 w-3.5" /> Copy existing
                  </Button>
                  <Button size="sm" variant="outline" className="border-border" onClick={() => openLogs(c)}>
                    <ScrollText className="mr-1 h-3.5 w-3.5" /> Logs
                  </Button>
                  <Button size="sm" variant="ghost" className="text-muted-foreground hover:text-down" onClick={() => remove(c)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
              {c.paused_until && (
                <div className="mt-3 rounded-lg border border-amber-500/25 bg-amber-500/5 px-3 py-2 text-xs text-amber-300/90">
                  Timed pause until {new Date(c.paused_until).toLocaleString()} — auto-resumes, existing legs stay protected.
                </div>
              )}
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
        <DialogContent className="max-h-[85vh] overflow-y-auto border-border bg-background sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="text-foreground">New Copier</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              Configure how trades flow from the master to every follower.
            </DialogDescription>
          </DialogHeader>

          <Tabs defaultValue="basic" className="w-full">
            <TabsList className="bg-card">
              <TabsTrigger value="basic" className="data-[state=active]:bg-warn-soft data-[state=active]:text-warn">Basic</TabsTrigger>
              <TabsTrigger value="risk" className="data-[state=active]:bg-warn-soft data-[state=active]:text-warn">Risk & Sizing</TabsTrigger>
              <TabsTrigger value="filters" className="data-[state=active]:bg-warn-soft data-[state=active]:text-warn">Filters & Mapping</TabsTrigger>
              <TabsTrigger value="guard" className="data-[state=active]:bg-warn-soft data-[state=active]:text-warn">Protection</TabsTrigger>
            </TabsList>

            <TabsContent value="basic" className="mt-4 space-y-4">
              {templates.length > 0 && (
                <div className="space-y-2 rounded-lg border border-amber-500/25 bg-amber-500/5 p-3">
                  <Label className="text-foreground/80">Start from a template</Label>
                  <div className="flex flex-wrap gap-2">
                    {templates.map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        onClick={() => applyTemplate(t.id)}
                        className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-xs font-medium text-amber-300 hover:bg-amber-500/20"
                      >
                        {t.name}
                      </button>
                    ))}
                  </div>
                  <p className="text-xs text-muted-foreground">Applies the template options to the master + followers picked below.</p>
                </div>
              )}
              <div className="space-y-2">
                <Label className="text-foreground/80">Copier name</Label>
                <Input className="border-border bg-card" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Main Copier" />
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Master account (source of trades)</Label>
                <Select value={form.master_account_id} onValueChange={(v) => setForm({ ...form, master_account_id: v })}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue placeholder="Choose master…" />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {accounts.map((a) => (
                      <SelectItem key={a.id} value={a.id}>
                        {a.label} ({a.platform})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Follower accounts (receive copies)</Label>
                <div className="space-y-2 rounded-lg border border-border bg-card/50 p-3">
                  {accounts.filter((a) => a.id !== form.master_account_id).length === 0 && (
                    <p className="text-xs text-muted-foreground">Bind more accounts to add followers.</p>
                  )}
                  {accounts
                    .filter((a) => a.id !== form.master_account_id)
                    .map((a) => (
                      <label key={a.id} className="flex cursor-pointer items-center gap-2 text-sm text-foreground/80">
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
                        {a.label} <span className="text-xs text-muted-foreground">({a.platform} · equity {a.equity.toFixed(0)})</span>
                      </label>
                    ))}
                </div>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-border bg-card/50 px-3 py-2.5">
                <span className="text-sm text-foreground/80">Reverse mode <span className="text-muted-foreground">(copy buy as sell)</span></span>
                <Switch checked={form.reverse_mode} onCheckedChange={(v) => setForm({ ...form, reverse_mode: v })} />
              </div>
            </TabsContent>

            <TabsContent value="risk" className="mt-4 space-y-4">
              <div className="space-y-2">
                <Label className="text-foreground/80">Risk type</Label>
                <Select value={form.risk_type} onValueChange={(v) => setForm({ ...form, risk_type: v as RiskType })}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {RISK_TYPES.map((r) => (
                      <SelectItem key={r.value} value={r.value}>
                        {r.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <p className="text-xs text-muted-foreground">{riskHint}</p>
              </div>
              {form.risk_type === "fixed_lot" && (
                <div className="space-y-2">
                  <Label className="text-foreground/80">Fixed lot</Label>
                  <Input className="border-border bg-card" type="number" step="0.01" value={form.lot} onChange={(e) => setForm({ ...form, lot: e.target.value })} />
                </div>
              )}
              {form.risk_type === "lot_multiplier" && (
                <div className="space-y-2">
                  <Label className="text-foreground/80">Multiplier (1.0 = 100%, 0.5 = 50%)</Label>
                  <Input className="border-border bg-card" type="number" step="0.05" value={form.multiplier} onChange={(e) => setForm({ ...form, multiplier: e.target.value })} />
                </div>
              )}
              {form.risk_type === "fixed_balance_multiplier" && (
                <div className="space-y-2">
                  <Label className="text-foreground/80">Balance per 1.0 lot</Label>
                  <Input className="border-border bg-card" type="number" value={form.balance_per_lot} onChange={(e) => setForm({ ...form, balance_per_lot: e.target.value })} />
                </div>
              )}
              {form.risk_type === "risk_percent" && (
                <div className="space-y-2">
                  <Label className="text-foreground/80">Risk % of follower equity (needs master SL)</Label>
                  <Input className="border-border bg-card" type="number" step="0.25" value={form.risk_percent} onChange={(e) => setForm({ ...form, risk_percent: e.target.value })} />
                </div>
              )}
              <div className="grid grid-cols-3 gap-3">
                <div className="space-y-2">
                  <Label className="text-foreground/80">Min lot</Label>
                  <Input className="border-border bg-card" type="number" step="0.01" value={form.min_lot} onChange={(e) => setForm({ ...form, min_lot: e.target.value })} />
                </div>
                <div className="space-y-2">
                  <Label className="text-foreground/80">Max lot</Label>
                  <Input className="border-border bg-card" type="number" value={form.max_lot} onChange={(e) => setForm({ ...form, max_lot: e.target.value })} />
                </div>
                <div className="space-y-2">
                  <Label className="text-foreground/80">Max deviation</Label>
                  <Input className="border-border bg-card" type="number" value={form.max_deviation} onChange={(e) => setForm({ ...form, max_deviation: e.target.value })} />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {[
                  ["copy_sl", "Copy Stop-Loss"],
                  ["copy_tp", "Copy Take-Profit"],
                  ["copy_pending", "Copy pending orders"],
                ].map(([key, label]) => (
                  <div key={key} className="flex items-center justify-between rounded-lg border border-border bg-card/50 px-3 py-2.5">
                    <span className="text-xs text-foreground/80">{label}</span>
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
                <Label className="text-foreground/80">Symbol filter</Label>
                <Select value={form.filter_mode} onValueChange={(v) => setForm({ ...form, filter_mode: v })}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="all">Copy all symbols</SelectItem>
                    <SelectItem value="include">Only listed symbols</SelectItem>
                    <SelectItem value="exclude">Exclude listed symbols</SelectItem>
                  </SelectContent>
                </Select>
                {form.filter_mode !== "all" && (
                  <Input
                    className="border-border bg-card"
                    placeholder="EURUSD, XAUUSD, BTCUSD"
                    value={form.filter_list}
                    onChange={(e) => setForm({ ...form, filter_list: e.target.value })}
                  />
                )}
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Symbol mapping (JSON)</Label>
                <Textarea
                  className="border-border bg-card font-mono text-xs"
                  rows={3}
                  placeholder={'{"EURUSD.a": "EURUSD", "GOLD": "XAUUSD"}'}
                  value={form.symbol_map_json}
                  onChange={(e) => setForm({ ...form, symbol_map_json: e.target.value })}
                />
                <p className="text-xs text-muted-foreground">Matching symbols sync automatically; map only the mismatches.</p>
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Trading hours — UTC (JSON)</Label>
                <Textarea
                  className="border-border bg-card font-mono text-xs"
                  rows={3}
                  placeholder='[{"days":[0,1,2,3,4],"from":"07:00","to":"20:00"}]'
                  value={form.hours_json}
                  onChange={(e) => setForm({ ...form, hours_json: e.target.value })}
                />
                <p className="text-xs text-muted-foreground">Empty = copy 24/7. days: Mon=0 … Sun=6.</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label className="text-foreground/80">Custom comment</Label>
                  <Input className="border-border bg-card" value={form.custom_comment} onChange={(e) => setForm({ ...form, custom_comment: e.target.value })} placeholder="EC-main" />
                </div>
                <div className="space-y-2">
                  <Label className="text-foreground/80">Copy expiry (minutes, 0 = off)</Label>
                  <Input className="border-border bg-card" type="number" value={form.copy_expiry_min} onChange={(e) => setForm({ ...form, copy_expiry_min: e.target.value })} />
                </div>
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Magic number filter</Label>
                <Select value={form.magic_mode} onValueChange={(v) => setForm({ ...form, magic_mode: v })}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="all">Any magic</SelectItem>
                    <SelectItem value="include">Only listed magics</SelectItem>
                    <SelectItem value="exclude">Exclude listed magics</SelectItem>
                    <SelectItem value="nonzero">Only EA trades (magic ≠ 0)</SelectItem>
                  </SelectContent>
                </Select>
                {form.magic_mode === "include" || form.magic_mode === "exclude" ? (
                  <Input
                    className="border-border bg-card"
                    placeholder="12345, 777"
                    value={form.magic_list}
                    onChange={(e) => setForm({ ...form, magic_list: e.target.value })}
                  />
                ) : null}
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Order comment filter</Label>
                <Select value={form.comment_mode} onValueChange={(v) => setForm({ ...form, comment_mode: v })}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="all">Any comment</SelectItem>
                    <SelectItem value="include">Only comments containing</SelectItem>
                    <SelectItem value="exclude">Exclude comments containing</SelectItem>
                  </SelectContent>
                </Select>
                {form.comment_mode !== "all" && (
                  <Input
                    className="border-border bg-card"
                    placeholder="news, grid, scalp"
                    value={form.comment_list}
                    onChange={(e) => setForm({ ...form, comment_list: e.target.value })}
                  />
                )}
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Per-symbol overrides (JSON)</Label>
                <Textarea
                  className="border-border bg-card font-mono text-xs"
                  rows={3}
                  placeholder='{"XAUUSD": {"risk_type": "fixed_lot", "risk_params": {"lot": 0.2}}}'
                  value={form.overrides_json}
                  onChange={(e) => setForm({ ...form, overrides_json: e.target.value })}
                />
                <p className="text-xs text-muted-foreground">Any copier option, specialised per symbol — the rest keep the defaults.</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label className="text-foreground/80">Min copy delay (sec)</Label>
                  <Input className="border-border bg-card" type="number" value={form.delay_min_sec} onChange={(e) => setForm({ ...form, delay_min_sec: e.target.value })} />
                </div>
                <div className="space-y-2">
                  <Label className="text-foreground/80">Max copy delay (sec, 0 = ∞)</Label>
                  <Input className="border-border bg-card" type="number" value={form.delay_max_sec} onChange={(e) => setForm({ ...form, delay_max_sec: e.target.value })} />
                </div>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-border bg-card/50 px-3 py-2.5">
                <span className="text-sm text-foreground/80">Strict close <span className="text-muted-foreground">(always close follower legs when master closes)</span></span>
                <Switch checked={form.strict_close} onCheckedChange={(v) => setForm({ ...form, strict_close: v })} />
              </div>
            </TabsContent>

            <TabsContent value="guard" className="mt-4 space-y-4">
              <div className="flex items-center justify-between rounded-lg border border-border bg-card/50 px-3 py-2.5">
                <div>
                  <span className="text-sm text-foreground/80">Equity Protection</span>
                  <p className="text-xs text-muted-foreground">24/7 monitoring of every follower account</p>
                </div>
                <Switch checked={form.guard_enabled} onCheckedChange={(v) => setForm({ ...form, guard_enabled: v })} />
              </div>
              {form.guard_enabled && (
                <>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-2">
                      <Label className="text-foreground/80">Min equity floor (account currency)</Label>
                      <Input className="border-border bg-card" type="number" value={form.guard_min_equity} onChange={(e) => setForm({ ...form, guard_min_equity: e.target.value })} />
                    </div>
                    <div className="space-y-2">
                      <Label className="text-foreground/80">Max daily loss %</Label>
                      <Input className="border-border bg-card" type="number" value={form.guard_max_daily_loss} onChange={(e) => setForm({ ...form, guard_max_daily_loss: e.target.value })} />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label className="text-foreground/80">On breach</Label>
                    <Select value={form.guard_action} onValueChange={(v) => setForm({ ...form, guard_action: v })}>
                      <SelectTrigger className="border-border bg-card">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent className="border-border bg-background">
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
            <Button variant="outline" className="border-border" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={create} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              <Copy className="mr-1 h-4 w-4" /> {busy ? "Creating…" : "Create & Activate"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ---------- logs dialog ---------- */}
      <Dialog open={!!logsFor} onOpenChange={(o) => !o && setLogsFor(null)}>
        <DialogContent className="max-h-[80vh] border-border bg-background sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="text-foreground">Copier Logs — {logsFor?.name}</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              Every copy action, skip reason and failure, newest first.
            </DialogDescription>
          </DialogHeader>
          <ScrollArea className="h-96 rounded-lg border border-border">
            <div className="divide-y divide-border/60">
              {logs === null && <div className="p-4 text-sm text-muted-foreground">Loading…</div>}
              {logs?.length === 0 && <div className="p-4 text-sm text-muted-foreground">No activity yet.</div>}
              {logs?.map((l) => (
                <div key={l.id} className="flex items-start gap-3 px-4 py-2.5">
                  <StatusBadge status={l.status} />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-foreground/80">{l.action}</div>
                    <div className="truncate text-xs text-muted-foreground">{l.detail}</div>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] text-muted-foreground/60">
                    {new Date(l.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </ScrollArea>
        </DialogContent>
      </Dialog>

      {/* ---------- timed pause dialog ---------- */}
      <Dialog open={pauseFor !== null} onOpenChange={(o) => !o && setPauseFor(null)}>
        <DialogContent className="border-border bg-background sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-foreground">Quick pause — {pauseFor?.name}</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              New copies stop immediately; open legs keep closing with the master. Auto-resumes when the timer ends.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-wrap gap-2">
            {[15, 30, 60, 240].map((m) => (
              <Button key={m} size="sm" variant="outline" className="border-border"
                onClick={() => pauseFor && quickPause(pauseFor, m)}>
                {m < 60 ? `${m} min` : `${m / 60} h`}
              </Button>
            ))}
          </div>
          <div className="flex items-end gap-2">
            <div className="flex-1 space-y-2">
              <Label className="text-foreground/80">Custom (minutes)</Label>
              <Input className="border-border bg-card" type="number" min={1} max={10080}
                value={pauseMinutes} onChange={(e) => setPauseMinutes(e.target.value)} />
            </div>
            <Button className="bg-amber-500 text-zinc-950 hover:bg-primary"
              onClick={() => pauseFor && quickPause(pauseFor, parseFloat(pauseMinutes) || 30)}>
              <Timer className="mr-1 h-4 w-4" /> Pause
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
