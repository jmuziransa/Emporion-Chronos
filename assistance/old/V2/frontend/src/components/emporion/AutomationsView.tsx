"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, fmtTime } from "@/lib/api";
import { EmptyState, SkeletonRows, StatusBadge } from "./bits";
import { MonoChip, Toolbar, itemsOf } from "./v3/shared";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { FlaskConical, Loader2, Play, Plus, Trash2, Zap } from "lucide-react";

/* ------------------------------------------------------------------- types */

interface RuleAction {
  type?: string;
  params?: unknown;
  [k: string]: unknown;
}

interface AutomationRule {
  id: string;
  name: string;
  trigger: { metric?: string; op?: string; value?: number | string };
  actions: RuleAction[];
  enabled: boolean;
  last_run: string | null;
  cooldown_sec?: number;
}

interface TestResult {
  triggered: boolean;
  metrics: Record<string, unknown>;
  would_do: string[];
}

interface AutomationRun {
  id: string;
  rule_id: string;
  rule_name?: string;
  triggered: boolean;
  actions_taken: string[];
  detail: string | null;
  created_at: string;
}

/* ----------------------------------------------------------------- options */

const METRICS = [
  { value: "daily_drawdown_pct", label: "daily_drawdown_pct — daily drawdown %" },
  { value: "daily_pnl", label: "daily_pnl — realized P/L today" },
  { value: "open_positions", label: "open_positions — count of open positions" },
  { value: "equity", label: "equity — total equity" },
  { value: "engine_status", label: "engine_status — an engine stopped" },
  { value: "time_utc_hhmm", label: "time_utc_hhmm — UTC time HHMM" },
  { value: "news_window", label: "news_window — inside high-impact news" },
];

const OPS = [">", ">=", "<", "<=", "==", "!="];

const ACTIONS: Array<{ type: string; label: string; paramHint?: string }> = [
  { type: "notify", label: "Notify — send to channels", paramHint: "channel id (optional)" },
  { type: "pause_engine", label: "Pause trading engines" },
  { type: "pause_copier", label: "Pause copiers" },
  { type: "close_all", label: "Close all open positions" },
  { type: "set_kill_switch", label: "Engage kill switch" },
];

function actionLabel(a: RuleAction): string {
  const t = typeof a.type === "string" ? a.type : "action";
  return t;
}

/* ------------------------------------------------------------------- view */

export function AutomationsView() {
  const [rules, setRules] = useState<AutomationRule[] | null>(null);
  const [runs, setRuns] = useState<AutomationRun[] | null>(null);
  const [testing, setTesting] = useState<Record<string, "loading" | TestResult>>({});
  const [deleting, setDeleting] = useState<AutomationRule | null>(null);
  const [busy, setBusy] = useState(false);

  // create dialog
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({
    name: "",
    metric: "daily_drawdown_pct",
    op: ">",
    value: "5",
    cooldown: "300",
  });
  const [checkedActions, setCheckedActions] = useState<Record<string, boolean>>({});
  const [actionParams, setActionParams] = useState<Record<string, string>>({});

  const load = async () => {
    const [r, rn] = await Promise.all([
      api.get<AutomationRule[] | { [k: string]: unknown }>("api/v1/automation/rules"),
      api.get<AutomationRun[] | { [k: string]: unknown }>("api/v1/automation/runs"),
    ]);
    setRules(r.ok ? itemsOf(r.data, "rules") : []);
    setRuns(rn.ok ? itemsOf(rn.data, "runs") : []);
  };

  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    return () => clearTimeout(initial);
  }, []);

  /* actions */
  const toggleEnabled = async (rule: AutomationRule, next: boolean) => {
    setRules((prev) => (prev ?? []).map((r) => (r.id === rule.id ? { ...r, enabled: next } : r)));
    const res = await api.patch(`api/v1/automation/rules/${rule.id}`, { enabled: next });
    if (!res.ok) {
      setRules((prev) => (prev ?? []).map((r) => (r.id === rule.id ? { ...r, enabled: !next } : r)));
      toast.error("Could not update rule");
    } else {
      toast.success(`Rule ${next ? "enabled" : "paused"}`);
    }
  };

  const testRule = async (rule: AutomationRule) => {
    setTesting((p) => ({ ...p, [rule.id]: "loading" }));
    const res = await api.post<TestResult>(`api/v1/automation/rules/${rule.id}/test`);
    if (res.ok) {
      setTesting((p) => ({ ...p, [rule.id]: res.data }));
    } else {
      setTesting((p) => {
        const c = { ...p };
        delete c[rule.id];
        return c;
      });
      toast.error(res.status === 404 ? "Automation engine warming up" : "Test failed");
    }
  };

  const doDelete = async () => {
    if (!deleting) return;
    const target = deleting;
    setDeleting(null);
    setBusy(true);
    const res = await api.del(`api/v1/automation/rules/${target.id}`);
    setBusy(false);
    if (res.ok) {
      toast.success(`Rule “${target.name}” deleted`);
      load();
    } else {
      toast.error("Delete failed");
    }
  };

  const doCreate = async () => {
    if (!draft.name.trim()) {
      toast.error("Rule name is required");
      return;
    }
    const actions = ACTIONS.filter((a) => checkedActions[a.type]).map((a) => ({
      type: a.type,
      ...(actionParams[a.type]?.trim() ? { params: actionParams[a.type].trim() } : {}),
    }));
    if (!actions.length) {
      toast.error("Pick at least one action");
      return;
    }
    const numeric = ["daily_drawdown_pct", "daily_pnl", "open_positions", "equity"].includes(draft.metric);
    setCreating(true);
    const res = await api.post("api/v1/automation/rules", {
      name: draft.name.trim(),
      trigger: {
        metric: draft.metric,
        op: draft.op,
        value: numeric ? Number(draft.value) || 0 : draft.value.trim(),
      },
      actions,
      cooldown_sec: Number(draft.cooldown) || 0,
    });
    setCreating(false);
    if (res.ok) {
      toast.success("Rule created");
      setCreateOpen(false);
      setDraft({ name: "", metric: "daily_drawdown_pct", op: ">", value: "5", cooldown: "300" });
      setCheckedActions({});
      setActionParams({});
      load();
    } else {
      toast.error(res.status === 404 ? "Automation engine warming up" : "Create failed");
    }
  };

  const ruleName = (r: { rule_id: string; rule_name?: string }) =>
    r.rule_name ?? (rules ?? []).find((x) => x.id === r.rule_id)?.name ?? r.rule_id.slice(0, 8);

  return (
    <div className="space-y-6">
      <Toolbar title="Automations" subtitle="If-this-then-that rules over live platform metrics.">
        <Button onClick={() => setCreateOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
          <Plus className="mr-2 h-4 w-4" /> New rule
        </Button>
      </Toolbar>

      {/* rules */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Zap className="h-4 w-4 text-warn" /> Rules
        </h3>
        {rules === null ? (
          <SkeletonRows rows={4} />
        ) : rules.length === 0 ? (
          <EmptyState
            title="No automation rules yet"
            hint='e.g. "daily_drawdown_pct > 5 → pause trading + notify"'
          />
        ) : (
          <div className="space-y-2">
            {rules.map((r) => {
              const test = testing[r.id];
              return (
                <div
                  key={r.id}
                  className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-background px-4 py-3"
                >
                  <div className="min-w-40 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-foreground">{r.name}</span>
                      <StatusBadge status={r.enabled ? "active" : "paused"} />
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      <MonoChip>
                        {r.trigger?.metric ?? "?"} {r.trigger?.op ?? "?"} {String(r.trigger?.value ?? "?")}
                      </MonoChip>
                      {(r.actions ?? []).map((a, i) => (
                        <Badge key={i} variant="outline" className="border-input text-[10px] text-foreground/80">
                          {actionLabel(a)}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <div className="text-right text-xs text-muted-foreground">
                    <div>last run</div>
                    <div className="font-mono text-muted-foreground">{r.last_run ? fmtTime(r.last_run) : "never"}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Popover>
                      <PopoverTrigger asChild>
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 border-border bg-card"
                          onClick={() => testRule(r)}
                        >
                          <FlaskConical className="mr-1 h-3.5 w-3.5 text-warn" /> Test
                        </Button>
                      </PopoverTrigger>
                      <PopoverContent className="w-80 border-border bg-background" align="end">
                        {test === "loading" ? (
                          <div className="flex items-center gap-2 text-sm text-muted-foreground">
                            <Loader2 className="h-4 w-4 animate-spin" /> evaluating rule…
                          </div>
                        ) : test ? (
                          <div className="space-y-3">
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                                Dry run
                              </span>
                              {test.triggered ? (
                                <Badge className="bg-up-soft text-up" variant="outline">
                                  would trigger
                                </Badge>
                              ) : (
                                <Badge variant="outline" className="border-input text-muted-foreground">
                                  not triggered
                                </Badge>
                              )}
                            </div>
                            <div className="space-y-1 rounded-lg border border-border bg-black/30 p-2 font-mono text-[11px] text-muted-foreground">
                              {Object.entries(test.metrics ?? {}).slice(0, 6).map(([k, v]) => (
                                <div key={k} className="flex justify-between gap-2">
                                  <span className="text-muted-foreground">{k}</span>
                                  <span>{String(v)}</span>
                                </div>
                              ))}
                              {Object.keys(test.metrics ?? {}).length === 0 && (
                                <span className="text-muted-foreground/60">no metrics</span>
                              )}
                            </div>
                            {(test.would_do ?? []).length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {test.would_do.map((w, i) => (
                                  <MonoChip key={i} className="border-warn/30 text-warn">
                                    {w}
                                  </MonoChip>
                                ))}
                              </div>
                            )}
                          </div>
                        ) : (
                          <div className="text-sm text-muted-foreground">click Test to evaluate</div>
                        )}
                      </PopoverContent>
                    </Popover>
                    <Switch checked={r.enabled} onCheckedChange={(v) => toggleEnabled(r, v)} />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() => setDeleting(r)}
                      className="h-8 border-border bg-card text-down hover:bg-accent hover:text-red-300"
                      aria-label={`delete ${r.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* runs history */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Play className="h-4 w-4 text-warn" /> Run History
        </h3>
        {runs === null ? (
          <SkeletonRows rows={4} />
        ) : runs.length === 0 ? (
          <EmptyState title="No runs recorded yet" hint="Runs appear when rules evaluate true" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                  <th className="px-2 py-2">Time</th>
                  <th className="px-2 py-2">Rule</th>
                  <th className="px-2 py-2">Triggered</th>
                  <th className="px-2 py-2">Actions taken</th>
                  <th className="px-2 py-2">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {runs.slice(0, 20).map((r) => (
                  <tr key={r.id} className="text-foreground/80">
                    <td className="whitespace-nowrap px-2 py-2 font-mono text-xs text-muted-foreground">
                      {r.created_at ? fmtTime(r.created_at) : "—"}
                    </td>
                    <td className="px-2 py-2 text-foreground/90">{ruleName(r)}</td>
                    <td className="px-2 py-2">
                      <StatusBadge status={r.triggered ? "filled" : "skipped"} />
                    </td>
                    <td className="px-2 py-2">
                      <div className="flex flex-wrap gap-1">
                        {(r.actions_taken ?? []).length === 0 ? (
                          <span className="text-xs text-muted-foreground/60">—</span>
                        ) : (
                          r.actions_taken.map((a, i) => (
                            <Badge key={i} variant="outline" className="border-input text-[10px] text-foreground/80">
                              {a}
                            </Badge>
                          ))
                        )}
                      </div>
                    </td>
                    <td className="max-w-64 truncate px-2 py-2 text-xs text-muted-foreground" title={r.detail ?? ""}>
                      {r.detail ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* delete confirm */}
      <AlertDialog open={deleting !== null} onOpenChange={(o) => !o && setDeleting(null)}>
        <AlertDialogContent className="border-border bg-background">
          <AlertDialogHeader>
            <AlertDialogTitle>Delete “{deleting?.name}”?</AlertDialogTitle>
            <AlertDialogDescription>
              The rule stops evaluating immediately. This cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-border bg-card">Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={doDelete} className="bg-red-600 text-white hover:bg-red-500">
              Delete rule
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* create dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-h-[85vh] overflow-y-auto border-border bg-background sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>New automation rule</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Name</Label>
              <Input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                placeholder="Circuit breaker — 5% daily drawdown"
                className="border-border bg-background text-sm"
              />
            </div>
            <div className="grid grid-cols-[1fr_80px_100px] gap-3">
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">When metric</Label>
                <Select value={draft.metric} onValueChange={(v) => setDraft({ ...draft, metric: v })}>
                  <SelectTrigger className="border-border bg-background font-mono text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {METRICS.map((m) => (
                      <SelectItem key={m.value} value={m.value} className="font-mono text-xs">
                        {m.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">Op</Label>
                <Select value={draft.op} onValueChange={(v) => setDraft({ ...draft, op: v })}>
                  <SelectTrigger className="border-border bg-background font-mono text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {OPS.map((o) => (
                      <SelectItem key={o} value={o} className="font-mono text-xs">
                        {o}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">Value</Label>
                <Input
                  value={draft.value}
                  onChange={(e) => setDraft({ ...draft, value: e.target.value })}
                  className="border-border bg-background font-mono text-xs"
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label className="text-xs text-muted-foreground">Then do</Label>
              {ACTIONS.map((a) => (
                <div key={a.type} className="rounded-lg border border-border bg-background p-3">
                  <div className="flex items-center gap-2">
                    <Checkbox
                      id={`act-${a.type}`}
                      checked={Boolean(checkedActions[a.type])}
                      onCheckedChange={(v) => setCheckedActions({ ...checkedActions, [a.type]: Boolean(v) })}
                    />
                    <Label htmlFor={`act-${a.type}`} className="cursor-pointer text-sm text-foreground/80">
                      {a.label}
                    </Label>
                  </div>
                  {checkedActions[a.type] && a.paramHint && (
                    <Input
                      value={actionParams[a.type] ?? ""}
                      onChange={(e) => setActionParams({ ...actionParams, [a.type]: e.target.value })}
                      placeholder={a.paramHint}
                      className="mt-2 border-border bg-background font-mono text-xs"
                    />
                  )}
                </div>
              ))}
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Cooldown (seconds between fires)</Label>
              <Input
                type="number"
                min="0"
                value={draft.cooldown}
                onChange={(e) => setDraft({ ...draft, cooldown: e.target.value })}
                className="border-border bg-background font-mono text-sm"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCreateOpen(false)} className="border-border bg-card">
              Cancel
            </Button>
            <Button onClick={doCreate} disabled={creating} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              {creating ? "Creating…" : "Create rule"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
