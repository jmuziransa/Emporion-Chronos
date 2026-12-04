"use client";

import { useCallback, useEffect, useState } from "react";
import { api, fmtTime } from "@/lib/api";
import type { BrokerAccount, GroupSummary, Strategy, StrategySignal } from "@/lib/types";
import { EmptyState, SideTag, SkeletonRows, StatusBadge } from "./bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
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
import { toast } from "sonner";
import { BrainCircuit, Pause, Play, Plus, Trash2, TrendingUp } from "lucide-react";

const ENTRY_KINDS: Array<{ value: string; label: string }> = [
  { value: "ma_cross", label: "MA Cross (fast/slow EMA)" },
  { value: "rsi_threshold", label: "RSI threshold" },
  { value: "breakout", label: "N-bar breakout" },
  { value: "price_above", label: "Price above level" },
  { value: "price_below", label: "Price below level" },
  { value: "scheduled", label: "Scheduled times" },
];

export function StrategiesView() {
  const [strategies, setStrategies] = useState<Strategy[] | null>(null);
  const [accounts, setAccounts] = useState<BrokerAccount[]>([]);
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [signalsFor, setSignalsFor] = useState<Strategy | null>(null);
  const [signals, setSignals] = useState<StrategySignal[] | null>(null);
  const [busy, setBusy] = useState(false);

  // create form
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [accountId, setAccountId] = useState("");
  const [groupId, setGroupId] = useState("none");
  const [symbols, setSymbols] = useState("EURUSD");
  const [entryKind, setEntryKind] = useState("ma_cross");
  const [fast, setFast] = useState("9");
  const [slow, setSlow] = useState("21");
  const [cooldown, setCooldown] = useState("1800");
  const [lot, setLot] = useState("0.10");
  const [slPips, setSlPips] = useState("20");
  const [useTrailing, setUseTrailing] = useState(true);
  const [useLadder, setUseLadder] = useState(false);
  const [twap, setTwap] = useState(false);

  const load = useCallback(async () => {
    const [s, a, g] = await Promise.all([
      api.get<{ strategies: Strategy[] }>("strategies"),
      api.get<{ accounts: BrokerAccount[] }>("accounts"),
      api.get<{ groups: GroupSummary[] }>("groups"),
    ]);
    if (s.ok) setStrategies(s.data.strategies);
    if (a.ok) setAccounts(a.data.accounts);
    if (g.ok) setGroups(g.data.groups);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, [load]);

  const openSignals = async (s: Strategy) => {
    setSignalsFor(s);
    setSignals(null);
    const res = await api.get<{ signals: StrategySignal[] }>(`strategies/${s.id}/signals`);
    if (res.ok) setSignals(res.data.signals);
  };

  const toggle = async (s: Strategy) => {
    const res = await api.post(`strategies/${s.id}/${s.status === "active" ? "stop" : "start"}`);
    if (res.ok) {
      toast.success(s.status === "active" ? "Strategy paused" : "Strategy started");
      load();
    }
  };

  const remove = async (s: Strategy) => {
    const res = await api.del(`strategies/${s.id}`);
    if (res.ok) {
      toast.success("Strategy deleted");
      load();
    }
  };

  const create = async () => {
    if (!name.trim() || !accountId) {
      toast.error("Name and hooked account are required");
      return;
    }
    setBusy(true);
    const rules: Record<string, unknown> =
      entryKind === "ma_cross"
        ? { entry: { kind: "ma_cross", fast: Number(fast), slow: Number(slow) },
            exit: { kind: "ma_cross", fast: Number(slow), slow: Number(fast) },
            cooldown_sec: Number(cooldown) }
        : { entry: { kind: entryKind }, cooldown_sec: Number(cooldown) };
    const execution: Record<string, unknown> = {};
    if (twap) execution.mode = "twap";
    if (useTrailing)
      execution.trailing = { trail_start_pips: 15, distance_pips: 10, step_pips: 2 };
    if (useLadder)
      execution.tp_ladder = [
        { tp_pips: 20, close_pct: 40 },
        { tp_pips: 40, close_pct: 30 },
        { tp_pips: 60, close_pct: 30 },
      ];

    const res = await api.post("strategies", {
      name,
      description,
      account_id: accountId,
      group_id: groupId === "none" ? null : groupId,
      symbols: symbols.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean),
      rules,
      risk: { lot: parseFloat(lot) || 0.1, sl_pips: parseFloat(slPips) || 0 },
      execution,
      start_active: false,
    });
    setBusy(false);
    if (res.ok) {
      toast.success("Strategy created — start it when ready");
      setCreateOpen(false);
      setName("");
      load();
    } else {
      toast.error("Create failed");
    }
  };

  const accountLabel = (id: string) =>
    accounts.find((a) => a.id === id)?.label || "account";
  const groupLabel = (id: string | null) =>
    id ? groups.find((g) => g.id === id)?.name || "group" : null;

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Strategies</h2>
          <p className="text-sm text-muted-foreground">
            Hook a strategy to your main account. If that account leads a group, its trades
            execute for the whole group.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
          <Plus className="mr-1 h-4 w-4" /> New Strategy
        </Button>
      </div>

      {strategies === null ? (
        <SkeletonRows rows={3} />
      ) : strategies.length === 0 ? (
        <EmptyState
          title="No strategies yet"
          hint="Create a rule-driven strategy and hook it to a main (leader) account."
        />
      ) : (
        <div className="space-y-3">
          {strategies.map((s) => (
            <div key={s.id} className="rounded-xl border border-border bg-card/60 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <BrainCircuit className="h-5 w-5 text-warn" />
                  <div>
                    <div className="flex items-center gap-2 font-semibold">
                      {s.name}
                      <StatusBadge status={s.status} />
                    </div>
                    <div className="text-xs text-muted-foreground">
                      {s.description || "—"} · trades {accountLabel(s.account_id)}
                      {groupLabel(s.group_id) ? ` · group ${groupLabel(s.group_id)}` : ""}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <div className="flex gap-1">
                    {s.symbols.map((sym) => (
                      <span key={sym} className="rounded bg-accent px-1.5 py-0.5 text-xs text-foreground/80">
                        {sym}
                      </span>
                    ))}
                  </div>
                  <Button size="sm" variant="outline" className="h-8 border-input" onClick={() => openSignals(s)}>
                    <TrendingUp className="mr-1 h-3.5 w-3.5" /> Signals
                  </Button>
                  <Button
                    size="sm"
                    variant={s.status === "active" ? "destructive" : "default"}
                    className={s.status === "active" ? "h-8" : "h-8 bg-amber-500 text-zinc-950 hover:bg-primary"}
                    onClick={() => toggle(s)}
                  >
                    {s.status === "active" ? <Pause className="mr-1 h-3.5 w-3.5" /> : <Play className="mr-1 h-3.5 w-3.5" />}
                    {s.status === "active" ? "Stop" : "Start"}
                  </Button>
                  <Button size="sm" variant="ghost" className="h-8 text-down" onClick={() => remove(s)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted-foreground">
                <span>Last signal: {s.last_signal_at ? fmtTime(s.last_signal_at) : "never"}</span>
                <span>Entry rule: {String((s.rules as Record<string, Record<string, unknown>>)?.entry?.kind || "—")}</span>
                <span>Size: {String((s.risk as Record<string, unknown>)?.lot ?? "—")} lots</span>
                <span>Mode: {String((s.execution as Record<string, unknown>)?.mode || "market")}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* create dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-h-[85vh] max-w-xl overflow-y-auto border-border bg-background">
          <DialogHeader>
            <DialogTitle>New Strategy</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Name</Label>
                <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="EURUSD Momentum" />
              </div>
              <div className="space-y-1.5">
                <Label>Symbols (comma separated)</Label>
                <Input value={symbols} onChange={(e) => setSymbols(e.target.value)} placeholder="EURUSD, XAUUSD" />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label>Description</Label>
              <Textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Hooked main account</Label>
                <Select value={accountId} onValueChange={setAccountId}>
                  <SelectTrigger>
                    <SelectValue placeholder="Main account" />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {accounts.map((a) => (
                      <SelectItem key={a.id} value={a.id}>
                        {a.label} · {a.platform}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Group context (optional)</Label>
                <Select value={groupId} onValueChange={setGroupId}>
                  <SelectTrigger>
                    <SelectValue placeholder="No group" />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="none">No group</SelectItem>
                    {groups.map((g) => (
                      <SelectItem key={g.id} value={g.id}>
                        {g.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Entry rule</Label>
                <Select value={entryKind} onValueChange={setEntryKind}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {ENTRY_KINDS.map((k) => (
                      <SelectItem key={k.value} value={k.value}>
                        {k.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Cooldown (seconds)</Label>
                <Input type="number" value={cooldown} onChange={(e) => setCooldown(e.target.value)} />
              </div>
            </div>
            {entryKind === "ma_cross" && (
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label>Fast EMA</Label>
                  <Input type="number" value={fast} onChange={(e) => setFast(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label>Slow EMA</Label>
                  <Input type="number" value={slow} onChange={(e) => setSlow(e.target.value)} />
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Lot size</Label>
                <Input type="number" step="0.01" value={lot} onChange={(e) => setLot(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label>Stop loss (pips)</Label>
                <Input type="number" value={slPips} onChange={(e) => setSlPips(e.target.value)} />
              </div>
            </div>
            <div className="space-y-2.5 rounded-lg border border-border bg-card/60 p-3">
              <Label className="text-xs uppercase tracking-wider text-muted-foreground">Smart execution</Label>
              <div className="flex items-center justify-between text-sm">
                <span>Trailing stop (15p start / 10p distance)</span>
                <Switch checked={useTrailing} onCheckedChange={setUseTrailing} />
              </div>
              <div className="flex items-center justify-between text-sm">
                <span>Take-profit ladder (20/40/60 pips)</span>
                <Switch checked={useLadder} onCheckedChange={setUseLadder} />
              </div>
              <div className="flex items-center justify-between text-sm">
                <span>TWAP execution (sliced entries)</span>
                <Switch checked={twap} onCheckedChange={setTwap} />
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button onClick={create} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              Create Strategy
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* signals dialog */}
      <Dialog open={!!signalsFor} onOpenChange={(o) => !o && setSignalsFor(null)}>
        <DialogContent className="max-w-2xl border-border bg-background">
          <DialogHeader>
            <DialogTitle>Signals — {signalsFor?.name}</DialogTitle>
          </DialogHeader>
          {signals === null ? (
            <SkeletonRows rows={4} />
          ) : signals.length === 0 ? (
            <EmptyState title="No signals yet" hint="Start the strategy to begin evaluating rules." />
          ) : (
            <div className="max-h-80 overflow-y-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="py-2">Time</th>
                    <th>Symbol</th>
                    <th>Side</th>
                    <th>Volume</th>
                    <th>Status</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {signals.map((sig) => (
                    <tr key={sig.id} className="border-b border-border/50">
                      <td className="py-2 text-xs text-muted-foreground">{fmtTime(sig.ts)}</td>
                      <td>{sig.symbol}</td>
                      <td><SideTag side={sig.side} /></td>
                      <td>{sig.volume}</td>
                      <td><StatusBadge status={sig.status} /></td>
                      <td className="max-w-40 truncate text-xs text-muted-foreground">{sig.detail || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
