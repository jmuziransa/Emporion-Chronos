"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { api, fmtMoney, fmtNum, fmtTime } from "@/lib/api";
import type { PortfolioOverview } from "@/lib/types";
import { EmptyState, SkeletonRows, StatCard, StatusBadge } from "./bits";
import { ListRow, MonoChip, Toolbar, itemsOf, putProxy } from "./v3/shared";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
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
import {
  ArrowRight,
  Calculator,
  Cpu,
  Power,
  Save,
  ShieldAlert,
  ShieldCheck,
  Timer,
  Wallet,
  X,
} from "lucide-react";

/* ------------------------------------------------------------------- types */

interface Guardrails {
  max_order_size: number;
  max_daily_trades: number;
  symbol_whitelist: string[];
  live_requires_approval: boolean;
}

interface RuleAction {
  type?: string;
  [k: string]: unknown;
}

interface AutomationRule {
  id: string;
  name: string;
  trigger: { metric?: string; op?: string; value?: number | string };
  actions: RuleAction[];
  enabled: boolean;
  last_run: string | null;
}

/* ------------------------------------------------------------------ helpers */

function NumField({
  label,
  value,
  onChange,
  step = "any",
  hint,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  step?: string;
  hint?: string;
}) {
  return (
    <div className="space-y-1.5">
      <Label className="text-xs text-muted-foreground">{label}</Label>
      <Input
        type="number"
        min="0"
        step={step}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="border-border bg-background font-mono text-sm"
      />
      {hint && <p className="text-[10px] leading-tight text-muted-foreground/60">{hint}</p>}
    </div>
  );
}

function ResultRow({ label, value, tone }: { label: string; value: string; tone?: "up" | "down" }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-border bg-background px-3 py-2.5">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span
        className={`font-mono text-sm font-semibold tabular-nums ${
          tone === "up" ? "text-up" : tone === "down" ? "text-down" : "text-foreground"
        }`}
      >
        {value}
      </span>
    </div>
  );
}

/* ---------------------------------------------------------------- sizers */

function FixedFractionalSizer() {
  const [account, setAccount] = useState("100000");
  const [riskPct, setRiskPct] = useState("1");
  const [stop, setStop] = useState("0.0050");
  const [contract, setContract] = useState("100000");
  const acct = Number(account) || 0;
  const pct = Number(riskPct) || 0;
  const sd = Number(stop) || 0;
  const cs = Number(contract) || 0;
  const riskAmt = (acct * pct) / 100;
  const perLot = sd * cs;
  const lots = perLot > 0 ? riskAmt / perLot : 0;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="grid gap-4 sm:grid-cols-2">
        <NumField label="Account size ($)" value={account} onChange={setAccount} />
        <NumField label="Risk per trade (%)" value={riskPct} onChange={setRiskPct} />
        <NumField
          label="Stop distance (price units)"
          value={stop}
          onChange={setStop}
          hint="e.g. 0.0050 = 50 pips on a 5-digit FX pair"
        />
        <NumField
          label="Contract size (units / lot)"
          value={contract}
          onChange={setContract}
          hint="100000 for standard FX lots"
        />
      </div>
      <div className="space-y-2">
        <ResultRow label="Risk amount" value={fmtMoney(riskAmt)} tone={pct > 3 ? "down" : undefined} />
        <ResultRow label="Risk per lot" value={fmtMoney(perLot)} />
        <ResultRow label="Position size (lots)" value={fmtNum(lots, 2)} tone="up" />
        <ResultRow label="Units" value={fmtNum(lots * cs, 0)} />
      </div>
    </div>
  );
}

function KellySizer() {
  const [winRate, setWinRate] = useState("55");
  const [avgWin, setAvgWin] = useState("200");
  const [avgLoss, setAvgLoss] = useState("100");
  const w = (Number(winRate) || 0) / 100;
  const aw = Number(avgWin) || 0;
  const al = Number(avgLoss) || 0;
  const valid = aw > 0 && al > 0 && w > 0 && w < 1;
  const payoff = valid ? aw / al : 0;
  const kelly = valid ? w - (1 - w) / payoff : 0;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="grid gap-4 sm:grid-cols-2">
        <NumField label="Win rate (%)" value={winRate} onChange={setWinRate} />
        <NumField label="Avg win ($)" value={avgWin} onChange={setAvgWin} />
        <NumField label="Avg loss ($)" value={avgLoss} onChange={setAvgLoss} />
        <div className="flex items-end">
          <p className="text-[10px] leading-tight text-muted-foreground/60">
            Kelly sizes aggressively — most desks trade half-Kelly or less.
          </p>
        </div>
      </div>
      <div className="space-y-2">
        <ResultRow label="Payoff ratio (win/loss)" value={fmtNum(payoff, 2)} />
        <ResultRow
          label="Kelly fraction"
          value={valid ? `${fmtNum(kelly * 100, 2)}%` : "—"}
          tone={valid ? (kelly > 0 ? "up" : "down") : undefined}
        />
        <ResultRow
          label="Half-Kelly (recommended)"
          value={valid ? `${fmtNum((kelly * 100) / 2, 2)}%` : "—"}
          tone={valid && kelly > 0 ? "up" : undefined}
        />
        {valid && kelly <= 0 && (
          <p className="text-xs text-down/80">
            Negative edge — Kelly says don&apos;t trade this system.
          </p>
        )}
      </div>
    </div>
  );
}

function AtrSizer() {
  const [atr, setAtr] = useState("0.0025");
  const [mult, setMult] = useState("2");
  const [account, setAccount] = useState("100000");
  const [riskPct, setRiskPct] = useState("1");
  const [contract, setContract] = useState("100000");
  const a = Number(atr) || 0;
  const m = Number(mult) || 0;
  const acct = Number(account) || 0;
  const pct = Number(riskPct) || 0;
  const cs = Number(contract) || 0;
  const stopDist = a * m;
  const riskAmt = (acct * pct) / 100;
  const perLot = stopDist * cs;
  const lots = perLot > 0 ? riskAmt / perLot : 0;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="grid gap-4 sm:grid-cols-2">
        <NumField label="ATR (price units)" value={atr} onChange={setAtr} />
        <NumField label="ATR multiple (stop = ATR × m)" value={mult} onChange={setMult} />
        <NumField label="Account size ($)" value={account} onChange={setAccount} />
        <NumField label="Risk per trade (%)" value={riskPct} onChange={setRiskPct} hint={`Contract: ${fmtNum(cs, 0)} units/lot`} />
      </div>
      <div className="space-y-2">
        <ResultRow label="Stop distance (ATR × m)" value={fmtNum(stopDist, 5)} />
        <ResultRow label="Risk amount" value={fmtMoney(riskAmt)} />
        <ResultRow label="Risk per lot" value={fmtMoney(perLot)} />
        <ResultRow label="Position size (lots)" value={fmtNum(lots, 2)} tone="up" />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------- view */

export function RiskView() {
  // guardrails
  const [guard, setGuard] = useState<Guardrails | null>(null);
  const [guardMissing, setGuardMissing] = useState(false);
  const [savingGuard, setSavingGuard] = useState(false);
  const [tagDraft, setTagDraft] = useState("");

  // kill switch + overview
  const [killOn, setKillOn] = useState<boolean | null>(null);
  const [killBusy, setKillBusy] = useState(false);
  const [confirmKill, setConfirmKill] = useState<"on" | "off" | null>(null);
  const [overview, setOverview] = useState<PortfolioOverview | null>(null);
  const [engineCount, setEngineCount] = useState<number | null>(null);

  // automation rules summary
  const [rules, setRules] = useState<AutomationRule[] | null>(null);

  const load = async () => {
    // v2 analytics overview — equity / drawdown / open positions
    api.get<PortfolioOverview>("analytics/overview").then((r) => {
      if (r.ok) setOverview(r.data);
    });
    // v3 aggregate overview — kill switch + engines
    api
      .get<{ by_category?: Record<string, Record<string, unknown>>; engines?: Record<string, unknown> }>(
        "api/v1/overview"
      )
      .then((r) => {
        if (!r.ok) return;
        const risk = r.data.by_category?.risk;
        if (risk && typeof risk.kill_switch === "boolean") setKillOn(risk.kill_switch);
        if (r.data.engines && typeof r.data.engines === "object") {
          setEngineCount(Object.keys(r.data.engines).length);
        }
      });
    // guardrails — router wraps payload as {ok, guardrails, source}
    api
      .get<Guardrails & { guardrails?: Guardrails }>("api/v1/ai/guardrails")
      .then((r) => {
        if (r.ok) {
          const g = r.data.guardrails ?? r.data;
          setGuard({
            max_order_size: Number(g.max_order_size ?? 0),
            max_daily_trades: Number(g.max_daily_trades ?? 0),
            symbol_whitelist: Array.isArray(g.symbol_whitelist) ? g.symbol_whitelist : [],
            live_requires_approval: Boolean(g.live_requires_approval),
          });
        } else {
          setGuardMissing(true);
        }
      });
    // automation rules (summary) — envelope {ok, rules:[…]}
    api
      .get<AutomationRule[] | { [k: string]: unknown }>("api/v1/automation/rules")
      .then((r) => setRules(r.ok ? itemsOf(r.data, "rules") : []));
  };

  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    return () => clearTimeout(initial);
  }, []);

  /* guardrails actions */
  const addTag = () => {
    const t = tagDraft.trim().toUpperCase();
    if (!t || !guard || guard.symbol_whitelist.includes(t)) return;
    setGuard({ ...guard, symbol_whitelist: [...guard.symbol_whitelist, t] });
    setTagDraft("");
  };
  const saveGuard = async () => {
    if (!guard) return;
    setSavingGuard(true);
    const res = await putProxy<Guardrails>("api/v1/ai/guardrails", guard);
    setSavingGuard(false);
    if (res.ok) toast.success("Guardrails saved");
    else toast.error(res.status === 404 ? "AI engine warming up — guardrails not mounted yet" : "Failed to save guardrails");
  };

  /* kill switch action */
  const doKill = async () => {
    const next = confirmKill === "on";
    setConfirmKill(null);
    setKillBusy(true);
    // route verified in backend/app/api/admin.py → POST /admin/kill-switch {enabled}
    const res = await api.post<{ kill_switch?: boolean }>("admin/kill-switch", { enabled: next });
    setKillBusy(false);
    if (res.ok) {
      setKillOn(typeof res.data.kill_switch === "boolean" ? res.data.kill_switch : next);
      toast.success(next ? "Kill switch engaged — trading halted" : "Kill switch released — trading resumed");
    } else if (res.status === 403) {
      toast.error("Admin role required for the kill switch");
    } else {
      toast.error("Kill switch endpoint unavailable");
    }
  };

  return (
    <div className="space-y-6">
      <Toolbar
        title="Risk"
        subtitle="Guardrails, kill switch, position sizing and daily risk state."
      />

      {/* daily risk state */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {overview === null ? (
          Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-card/60" />
          ))
        ) : (
          <>
            <StatCard label="Equity" value={fmtMoney(overview.total_equity)} icon={<Wallet className="h-4 w-4" />} />
            <StatCard
              label="Total P/L"
              value={fmtMoney(overview.total_pl)}
              tone={overview.total_pl >= 0 ? "up" : "down"}
              sub={`${overview.trades} closed trades`}
            />
            <StatCard
              label="Max Drawdown"
              value={`${fmtNum(overview.max_drawdown_pct, 2)}%`}
              tone={overview.max_drawdown_pct > 20 ? "down" : "neutral"}
            />
            <StatCard
              label="Open Positions"
              value={fmtNum(overview.open_positions, 0)}
              sub={engineCount != null ? `${engineCount} engines registered` : undefined}
              icon={<Cpu className="h-4 w-4" />}
            />
          </>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* kill switch */}
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground/90">
              <Power className="h-4 w-4 text-warn" /> Kill Switch
            </h3>
            {killOn === null ? (
              <span className="text-xs text-muted-foreground/60">state unknown</span>
            ) : killOn ? (
              <StatusBadge status="error" />
            ) : (
              <StatusBadge status="active" />
            )}
          </div>
          <div
            className={`rounded-lg border p-4 ${
              killOn ? "border-red-500/40 bg-red-500/5" : "border-border bg-background"
            }`}
          >
            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  {killOn ? (
                    <ShieldAlert className="h-5 w-5 text-down" />
                  ) : (
                    <ShieldCheck className="h-5 w-5 text-up" />
                  )}
                  <span className={`text-sm font-semibold ${killOn ? "text-red-300" : "text-emerald-300"}`}>
                    {killOn ? "Engaged — all engine trading halted" : "Cleared — trading active"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Instantly halts every trading engine (copier, strategies, execution).
                </p>
              </div>
              <Switch
                checked={killOn === true}
                disabled={killBusy}
                onCheckedChange={(v) => setConfirmKill(v ? "on" : "off")}
                className="data-[state=checked]:bg-red-500"
              />
            </div>
          </div>
          <p className="mt-3 text-[10px] text-muted-foreground/60">
            Route: POST /admin/kill-switch · admin role required
          </p>
        </div>

        {/* guardrails */}
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground/90">
              <ShieldAlert className="h-4 w-4 text-warn" /> AI Guardrails
            </h3>
            {guardMissing && <span className="text-xs text-warn/80">AI engine warming up</span>}
          </div>
          {guard === null ? (
            <SkeletonRows rows={4} />
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <NumField
                  label="Max order size (lots)"
                  value={String(guard.max_order_size)}
                  onChange={(v) => setGuard({ ...guard, max_order_size: Number(v) || 0 })}
                />
                <NumField
                  label="Max daily trades"
                  value={String(guard.max_daily_trades)}
                  onChange={(v) => setGuard({ ...guard, max_daily_trades: Number(v) || 0 })}
                  step="1"
                />
              </div>
              <div className="mt-4 space-y-2">
                <Label className="text-xs text-muted-foreground">Symbol whitelist</Label>
                <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border bg-background p-2">
                  {guard.symbol_whitelist.length === 0 && (
                    <span className="px-1 text-xs text-muted-foreground/60">empty — AI may trade any symbol</span>
                  )}
                  {guard.symbol_whitelist.map((s) => (
                    <span
                      key={s}
                      className="inline-flex items-center gap-1 rounded-md border border-warn/30 bg-warn-soft px-2 py-0.5 font-mono text-xs text-warn"
                    >
                      {s}
                      <button
                        onClick={() =>
                          setGuard({
                            ...guard,
                            symbol_whitelist: guard.symbol_whitelist.filter((x) => x !== s),
                          })
                        }
                        className="text-warn/60 hover:text-warn"
                        aria-label={`remove ${s}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                  <input
                    value={tagDraft}
                    onChange={(e) => setTagDraft(e.target.value.toUpperCase())}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addTag();
                      }
                    }}
                    placeholder="add symbol…"
                    className="min-w-24 flex-1 bg-transparent px-1 font-mono text-xs text-foreground/90 outline-none placeholder:text-muted-foreground/60"
                  />
                </div>
              </div>
              <div className="mt-4 flex items-center justify-between rounded-lg border border-border bg-background px-3 py-2.5">
                <div>
                  <div className="text-sm text-foreground/80">Live trading requires approval</div>
                  <div className="text-xs text-muted-foreground/60">AI proposals for live accounts need a human sign-off</div>
                </div>
                <Switch
                  checked={guard.live_requires_approval}
                  onCheckedChange={(v) => setGuard({ ...guard, live_requires_approval: v })}
                />
              </div>
              <Button
                onClick={saveGuard}
                disabled={savingGuard}
                className="mt-4 w-full bg-amber-500 text-zinc-950 hover:bg-primary"
              >
                <Save className="mr-2 h-4 w-4" /> {savingGuard ? "Saving…" : "Save guardrails"}
              </Button>
            </>
          )}
        </div>
      </div>

      {/* position sizer */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Calculator className="h-4 w-4 text-warn" /> Position Sizer
        </h3>
        <p className="mb-4 text-xs text-muted-foreground">
          Pure client-side math — nothing is sent to the server.
        </p>
        <Tabs defaultValue="fixed">
          <TabsList className="border border-border bg-background">
            <TabsTrigger value="fixed">Fixed Fractional</TabsTrigger>
            <TabsTrigger value="kelly">Kelly</TabsTrigger>
            <TabsTrigger value="atr">ATR-based</TabsTrigger>
          </TabsList>
          <TabsContent value="fixed" className="mt-4">
            <FixedFractionalSizer />
          </TabsContent>
          <TabsContent value="kelly" className="mt-4">
            <KellySizer />
          </TabsContent>
          <TabsContent value="atr" className="mt-4">
            <AtrSizer />
          </TabsContent>
        </Tabs>
      </div>

      {/* automation rules summary */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground/90">
            <Timer className="h-4 w-4 text-warn" /> Pre-trade Automation Rules
          </h3>
          <Link
            href="/dashboard/automations"
            className="flex items-center gap-1 text-xs font-medium text-warn hover:text-warn"
          >
            Manage <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
        {rules === null ? (
          <SkeletonRows rows={3} />
        ) : rules.length === 0 ? (
          <EmptyState
            title="No automation rules yet"
            hint="Rules like “daily_drawdown_pct > 5 → pause trading” live in Automations"
          />
        ) : (
          <div>
            {rules.slice(0, 6).map((r) => (
              <ListRow
                key={r.id}
                label={r.name}
                value={
                  <span className="flex flex-wrap items-center justify-end gap-2">
                    <MonoChip>
                      {r.trigger?.metric ?? "?"} {r.trigger?.op ?? "?"} {String(r.trigger?.value ?? "?")}
                    </MonoChip>
                    <StatusBadge status={r.enabled ? "active" : "paused"} />
                    <span className="text-xs text-muted-foreground/60">{r.last_run ? fmtTime(r.last_run) : "never run"}</span>
                  </span>
                }
              />
            ))}
            {rules.length > 6 && (
              <p className="mt-2 text-right text-xs text-muted-foreground/60">+{rules.length - 6} more in Automations</p>
            )}
          </div>
        )}
      </div>

      {/* kill switch confirm */}
      <AlertDialog open={confirmKill !== null} onOpenChange={(o) => !o && setConfirmKill(null)}>
        <AlertDialogContent className="border-border bg-background">
          <AlertDialogHeader>
            <AlertDialogTitle className={confirmKill === "on" ? "text-down" : "text-up"}>
              {confirmKill === "on" ? "Engage kill switch?" : "Release kill switch?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {confirmKill === "on"
                ? "Every trading engine (copier, strategies, execution) halts immediately. Open positions are kept but no new orders are placed."
                : "Trading engines resume placing orders. Make sure guardrails are set the way you want them."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-border bg-card">Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={doKill}
              className={
                confirmKill === "on" ? "bg-red-600 text-white hover:bg-red-500" : "bg-emerald-600 text-white hover:bg-emerald-500"
              }
            >
              {confirmKill === "on" ? "Engage" : "Release"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
