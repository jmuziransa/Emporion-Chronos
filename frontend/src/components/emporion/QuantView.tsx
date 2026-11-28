"use client";

import { useCallback, useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import { api, fmtNum } from "@/lib/api";
import { SkeletonRows, StatusBadge } from "@/components/emporion/bits";
import {
  EmptyState,
  JsonEditor,
  KVRow,
  SectionHeader,
  asList,
  shortTs,
  type MetricTone,
} from "@/components/emporion/v3/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { toast } from "sonner";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Brain,
  ChevronDown,
  Gauge,
  Loader2,
  Plus,
  RefreshCw,
  Sigma,
  SlidersHorizontal,
  Workflow,
} from "lucide-react";

/* ------------------------------ types ------------------------------ */
/* Match the quant API contracts exactly. */

type QuantJobKind = "factors" | "pairs" | "ml" | "optimize";

interface QuantJob {
  id: string;
  kind: QuantJobKind;
  status: string;
  result: Record<string, unknown> | null;
  created_at: string;
}

interface FactorDef {
  id: string;
  name: string;
  description: string;
}

interface PairsAnalysis {
  cointegrated: boolean;
  adf_stat: number;
  half_life: number;
  spread: number[];
  zscore: number[];
}

const SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "XAUUSD", "BTCUSD", "ETHUSD"];
const TIMEFRAMES = ["M15", "H1", "H4", "D1"];

const KIND_STYLE: Record<QuantJobKind, string> = {
  factors: "bg-sky-500/10 text-sky-400 border-sky-500/30",
  pairs: "bg-violet-500/10 text-violet-400 border-violet-500/30",
  ml: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  optimize: "bg-amber-500/10 text-amber-400 border-amber-500/30",
};

const PARAM_DEFAULTS: Record<QuantJobKind, string> = {
  factors: JSON.stringify({ symbol: "EURUSD", timeframe: "H1", factors: ["momentum", "volatility"] }, null, 2),
  pairs: JSON.stringify({ symbol_a: "EURUSD", symbol_b: "GBPUSD", timeframe: "H1" }, null, 2),
  ml: JSON.stringify({ symbol: "EURUSD", timeframe: "H1", horizon: 12 }, null, 2),
  optimize: JSON.stringify(
    { symbol: "EURUSD", timeframe: "H1", fast: [5, 8, 12], slow: [20, 30, 40], objective: "sharpe" },
    null,
    2
  ),
};

/* ----------------------------- helpers ----------------------------- */

function numberMap(v: unknown): Record<string, number> | null {
  if (v && typeof v === "object" && !Array.isArray(v)) {
    const out: Record<string, number> = {};
    let any = false;
    for (const [k, val] of Object.entries(v as Record<string, unknown>)) {
      if (typeof val === "number" && Number.isFinite(val)) {
        out[k] = val;
        any = true;
      }
    }
    return any ? out : null;
  }
  return null;
}

function rowsOf(v: unknown): Array<Record<string, number | string>> | null {
  if (!Array.isArray(v) || v.length === 0) return null;
  const rows = v.filter(
    (r): r is Record<string, number | string> =>
      !!r && typeof r === "object" && !Array.isArray(r)
  );
  return rows.length ? rows : null;
}

function pickNumber(obj: unknown, keys: string[]): number | null {
  if (!obj || typeof obj !== "object") return null;
  const rec = obj as Record<string, unknown>;
  for (const k of keys) {
    const v = rec[k];
    if (typeof v === "number" && Number.isFinite(v)) return v;
  }
  return null;
}

function pickMap(result: Record<string, unknown> | null, keys: string[]): Record<string, number> | null {
  if (!result) return null;
  for (const k of keys) {
    const m = numberMap(result[k]);
    if (m) return m;
  }
  return null;
}

function pickRows(result: Record<string, unknown> | null, keys: string[]): Array<Record<string, number | string>> | null {
  if (!result) return null;
  for (const k of keys) {
    const r = rowsOf(result[k]);
    if (r) return r;
  }
  return null;
}

function PrettyJson({ data }: { data: unknown }) {
  return (
    <pre className="max-h-64 overflow-auto rounded-lg border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs text-zinc-400">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

function ScoreBar({ label, value }: { label: string; value: number | null }) {
  const pct = value == null ? 0 : Math.max(0, Math.min(100, value <= 1 ? value * 100 : value));
  return (
    <div>
      <div className="mb-1 flex items-center justify-between text-xs">
        <span className="text-zinc-400">{label}</span>
        <span className="font-mono tabular-nums text-zinc-300">
          {value == null ? "—" : `${fmtNum(value <= 1 ? value * 100 : value, 1)}%`}
        </span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-zinc-800">
        <div className="h-full rounded-full bg-emerald-500/70" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

const CHART_TOOLTIP = {
  background: "#18181b",
  border: "1px solid #3f3f46",
  borderRadius: 8,
  fontSize: 12,
};

function SeriesChart({
  values,
  color,
  refLines = [],
}: {
  values: number[];
  color: string;
  refLines?: number[];
}) {
  const data = values.map((v, i) => ({ i, v }));
  return (
    <div className="h-44">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
          <XAxis dataKey="i" stroke="#52525b" fontSize={10} tickLine={false} minTickGap={48} />
          <YAxis stroke="#52525b" fontSize={10} tickLine={false} domain={["auto", "auto"]} width={52} />
          <Tooltip
            contentStyle={CHART_TOOLTIP}
            labelStyle={{ color: "#a1a1aa" }}
            formatter={(v) => [fmtNum(Number(v), 4), "value"]}
          />
          {refLines.map((y) => (
            <ReferenceLine key={y} y={y} stroke="#52525b" strokeDasharray="4 4" />
          ))}
          <Line type="monotone" dataKey="v" stroke={color} strokeWidth={1.5} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------ jobs tab --------------------------- */

function JobsTab({
  jobs,
  loading,
  createAndRun,
  busy,
  reload,
}: {
  jobs: QuantJob[];
  loading: boolean;
  createAndRun: (kind: QuantJobKind, params: Record<string, unknown>) => Promise<boolean>;
  busy: boolean;
  reload: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<QuantJobKind>("factors");
  const [params, setParams] = useState(PARAM_DEFAULTS.factors);
  const [expanded, setExpanded] = useState<string | null>(null);

  const submit = async () => {
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(params) as Record<string, unknown>;
    } catch {
      toast.error("Params are not valid JSON — fix and retry");
      return;
    }
    const ok = await createAndRun(kind, parsed);
    if (ok) setOpen(false);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-zinc-500">
          Factor analysis, pairs studies, ML training and parameter optimization — all as jobs.
        </p>
        <Button onClick={() => setOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
          <Plus className="mr-1 h-4 w-4" /> New job
        </Button>
      </div>

      {loading && jobs.length === 0 ? (
        <SkeletonRows rows={4} />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Sigma className="h-6 w-6" />}
          title="No quant jobs yet"
          hint="Launch a factors, pairs, ML or optimizer job to populate the research history."
        />
      ) : (
        <div className="space-y-2">
          {jobs.map((j) => (
            <div key={j.id} className="rounded-xl border border-zinc-800 bg-zinc-900/60">
              <div className="flex items-center justify-between px-4 py-3">
                <div className="flex items-center gap-3">
                  <span
                    className={cn(
                      "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium",
                      KIND_STYLE[j.kind] ?? KIND_STYLE.factors
                    )}
                  >
                    {j.kind}
                  </span>
                  <StatusBadge status={j.status} />
                  <span className="font-mono text-xs text-zinc-600">{j.id.slice(0, 8)}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-zinc-500">{shortTs(j.created_at)}</span>
                  {j.result && Object.keys(j.result).length > 0 && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 px-2"
                      onClick={() => setExpanded(expanded === j.id ? null : j.id)}
                    >
                      <ChevronDown
                        className={cn("h-3.5 w-3.5 transition", expanded === j.id && "rotate-180")}
                      />
                    </Button>
                  )}
                </div>
              </div>
              {expanded === j.id && j.result && (
                <div className="border-t border-zinc-800 p-4">
                  <PrettyJson data={j.result} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-xl border-zinc-800 bg-zinc-950">
          <DialogHeader>
            <DialogTitle>New quant job</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label>Kind</Label>
              <Select
                value={kind}
                onValueChange={(v) => {
                  const k = v as QuantJobKind;
                  setKind(k);
                  setParams(PARAM_DEFAULTS[k]);
                }}
              >
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="border-zinc-800 bg-zinc-950">
                  <SelectItem value="factors">Factors analysis</SelectItem>
                  <SelectItem value="pairs">Pairs study</SelectItem>
                  <SelectItem value="ml">ML training</SelectItem>
                  <SelectItem value="optimize">Optimizer</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <JsonEditor value={params} onChange={setParams} rows={10} />
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={submit} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
              {busy && <Loader2 className="mr-1 h-4 w-4 animate-spin" />}
              Create &amp; run
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <div>
        <Button size="sm" variant="outline" className="border-zinc-700" onClick={reload}>
          <RefreshCw className="mr-1 h-3.5 w-3.5" /> Refresh
        </Button>
      </div>
    </div>
  );
}

/* ---------------------------- factors tab -------------------------- */

function FactorsTab({
  catalog,
  catalogLoading,
  pending,
  result,
  createAndRun,
  busy,
}: {
  catalog: FactorDef[];
  catalogLoading: boolean;
  pending: boolean;
  result: QuantJob | null;
  createAndRun: (kind: QuantJobKind, params: Record<string, unknown>) => Promise<boolean>;
  busy: boolean;
}) {
  const [symbol, setSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("H1");
  const [selected, setSelected] = useState<string[]>([]);

  const toggleFactor = (id: string) =>
    setSelected((prev) => (prev.includes(id) ? prev.filter((f) => f !== id) : [...prev, id]));

  const run = async () => {
    if (selected.length === 0) {
      toast.error("Pick at least one factor");
      return;
    }
    await createAndRun("factors", { symbol, timeframe, factors: selected });
  };

  const ic = pickMap(result?.result ?? null, ["ic", "ics", "factor_ic", "factors"]);

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-200">
          <Gauge className="h-4 w-4 text-amber-400" /> Run factor analysis
        </h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5">
            <Label>Symbol</Label>
            <Select value={symbol} onValueChange={setSymbol}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {SYMBOLS.map((s) => (
                  <SelectItem key={s} value={s}>
                    {s}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Timeframe</Label>
            <Select value={timeframe} onValueChange={setTimeframe}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {TIMEFRAMES.map((t) => (
                  <SelectItem key={t} value={t}>
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex items-end">
            <Button
              onClick={run}
              disabled={busy || pending}
              className="w-full bg-amber-500 text-zinc-950 hover:bg-amber-400"
            >
              {busy || pending ? (
                <Loader2 className="mr-1 h-4 w-4 animate-spin" />
              ) : (
                <Gauge className="mr-1 h-4 w-4" />
              )}
              Run analysis
            </Button>
          </div>
        </div>
      </div>

      <div>
        <h3 className="mb-3 text-sm font-semibold text-zinc-200">Factor catalog</h3>
        {catalogLoading ? (
          <SkeletonRows rows={4} />
        ) : catalog.length === 0 ? (
          <EmptyState
            icon={<Gauge className="h-6 w-6" />}
            title="Factor catalog is empty"
            hint="The quant engine exposes available factors here once booted."
          />
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {catalog.map((f) => {
              const on = selected.includes(f.id);
              return (
                <button
                  key={f.id}
                  onClick={() => toggleFactor(f.id)}
                  className={cn(
                    "rounded-xl border p-4 text-left transition",
                    on
                      ? "border-amber-500/50 bg-amber-500/5"
                      : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-sm font-medium text-zinc-200">{f.name}</span>
                    <span
                      className={cn(
                        "h-2.5 w-2.5 rounded-full border",
                        on ? "border-amber-400 bg-amber-400" : "border-zinc-600"
                      )}
                    />
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">{f.description || f.id}</p>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {pending && (
        <div className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Factors job running — polling every 2s…
        </div>
      )}

      {result && !pending && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-zinc-200">
            Information coefficients — {result.status === "done" ? "latest run" : "run failed"}
          </h3>
          {result.status !== "done" ? (
            <p className="text-sm text-red-400">Job failed — see the Jobs tab for details.</p>
          ) : ic ? (
            <div className="overflow-hidden rounded-lg border border-zinc-800">
              <table className="w-full text-sm">
                <thead className="bg-zinc-900">
                  <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wider text-zinc-500">
                    <th className="px-3 py-2 font-medium">Factor</th>
                    <th className="px-3 py-2 text-right font-medium">IC</th>
                    <th className="px-3 py-2 font-medium">Signal strength</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(ic)
                    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
                    .map(([k, v]) => {
                      const tone: MetricTone = v >= 0 ? "up" : "down";
                      return (
                        <tr key={k} className="border-b border-zinc-800/50 last:border-0">
                          <td className="px-3 py-2 text-zinc-300">{k}</td>
                          <td
                            className={cn(
                              "px-3 py-2 text-right font-mono tabular-nums",
                              tone === "up" ? "text-emerald-400" : "text-red-400"
                            )}
                          >
                            {fmtNum(v, 4)}
                          </td>
                          <td className="px-3 py-2">
                            <div className="h-2 w-40 overflow-hidden rounded-full bg-zinc-800">
                              <div
                                className={cn(
                                  "h-full rounded-full",
                                  tone === "up" ? "bg-emerald-500/70" : "bg-red-500/70"
                                )}
                                style={{ width: `${Math.min(100, Math.abs(v) * 200)}%` }}
                              />
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          ) : (
            <PrettyJson data={result.result} />
          )}
        </div>
      )}
    </div>
  );
}

/* ----------------------------- pairs tab --------------------------- */

function PairsTab() {
  const [symbolA, setSymbolA] = useState("EURUSD");
  const [symbolB, setSymbolB] = useState("GBPUSD");
  const [timeframe, setTimeframe] = useState("H1");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PairsAnalysis | null>(null);

  const analyze = async () => {
    if (symbolA === symbolB) {
      toast.error("Pick two different symbols");
      return;
    }
    setBusy(true);
    setResult(null);
    const res = await api.post<PairsAnalysis>("quant/pairs/analyze", {
      symbol_a: symbolA,
      symbol_b: symbolB,
      timeframe,
    });
    setBusy(false);
    if (res.ok && res.data) {
      setResult(res.data);
      toast.success(res.data.cointegrated ? "Pair looks cointegrated" : "Pair is not cointegrated");
    } else {
      toast.error("Pairs analysis failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-200">
          <Workflow className="h-4 w-4 text-amber-400" /> Pairs analyzer
        </h3>
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-1.5">
            <Label>Symbol A</Label>
            <Select value={symbolA} onValueChange={setSymbolA}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {SYMBOLS.map((s) => (
                  <SelectItem key={s} value={s}>
                    {s}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Symbol B</Label>
            <Select value={symbolB} onValueChange={setSymbolB}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {SYMBOLS.map((s) => (
                  <SelectItem key={s} value={s}>
                    {s}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Timeframe</Label>
            <Select value={timeframe} onValueChange={setTimeframe}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {TIMEFRAMES.map((t) => (
                  <SelectItem key={t} value={t}>
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex items-end">
            <Button
              onClick={analyze}
              disabled={busy}
              className="w-full bg-amber-500 text-zinc-950 hover:bg-amber-400"
            >
              {busy ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Workflow className="mr-1 h-4 w-4" />}
              Analyze
            </Button>
          </div>
        </div>
      </div>

      {result ? (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h4 className="text-sm font-semibold text-zinc-200">
                  {symbolA} / {symbolB}
                </h4>
                <span
                  className={cn(
                    "rounded-md border px-2 py-0.5 text-xs font-medium",
                    result.cointegrated
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
                      : "border-red-500/30 bg-red-500/10 text-red-400"
                  )}
                >
                  {result.cointegrated ? "cointegrated" : "not cointegrated"}
                </span>
              </div>
              <div className="space-y-0">
                <KVRow label="ADF stat" value={fmtNum(result.adf_stat, 4)} tone={result.adf_stat < 0 ? "up" : "down"} />
                <KVRow label="Half-life (bars)" value={fmtNum(result.half_life, 1)} />
                <KVRow label="Spread points" value={fmtNum(result.spread?.length ?? 0, 0)} />
                <KVRow label="Z-score points" value={fmtNum(result.zscore?.length ?? 0, 0)} />
              </div>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 lg:col-span-2">
              <h4 className="mb-3 text-sm font-semibold text-zinc-200">Spread</h4>
              <SeriesChart values={result.spread ?? []} color="#f59e0b" refLines={[0]} />
            </div>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
            <h4 className="mb-3 text-sm font-semibold text-zinc-200">Z-score (±2 entry bands)</h4>
            <SeriesChart values={result.zscore ?? []} color="#38bdf8" refLines={[0, 2, -2]} />
          </div>
        </>
      ) : (
        <EmptyState
          icon={<Workflow className="h-6 w-6" />}
          title="No analysis yet"
          hint="Pick two symbols and analyze cointegration, half-life, spread and z-score."
        />
      )}
    </div>
  );
}

/* ------------------------------- ml tab ---------------------------- */

function MLTab({
  pending,
  result,
  createAndRun,
  busy,
}: {
  pending: boolean;
  result: QuantJob | null;
  createAndRun: (kind: QuantJobKind, params: Record<string, unknown>) => Promise<boolean>;
  busy: boolean;
}) {
  const [symbol, setSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("H1");
  const [horizon, setHorizon] = useState("12");

  const train = async () => {
    await createAndRun("ml", { symbol, timeframe, horizon: Number(horizon) || 12 });
  };

  const res = result?.result ?? null;
  const accuracy = pickNumber(res, ["accuracy", "acc"]);
  const precision = pickNumber(res, ["precision"]);
  const recall = pickNumber(res, ["recall"]);
  const f1 = pickNumber(res, ["f1", "f1_score"]);
  const importance = pickMap(res, ["feature_importance", "importance", "features"]);
  const sortedImportance = importance
    ? Object.entries(importance).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
    : [];
  const maxImp = sortedImportance.length
    ? Math.max(...sortedImportance.map(([, v]) => Math.abs(v)), 1e-9)
    : 1;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-200">
          <Brain className="h-4 w-4 text-amber-400" /> Quick ML train
        </h3>
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-1.5">
            <Label>Symbol</Label>
            <Select value={symbol} onValueChange={setSymbol}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {SYMBOLS.map((s) => (
                  <SelectItem key={s} value={s}>
                    {s}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Timeframe</Label>
            <Select value={timeframe} onValueChange={setTimeframe}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-zinc-800 bg-zinc-950">
                {TIMEFRAMES.map((t) => (
                  <SelectItem key={t} value={t}>
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Horizon (bars)</Label>
            <Input type="number" value={horizon} onChange={(e) => setHorizon(e.target.value)} />
          </div>
          <div className="flex items-end">
            <Button
              onClick={train}
              disabled={busy || pending}
              className="w-full bg-amber-500 text-zinc-950 hover:bg-amber-400"
            >
              {busy || pending ? (
                <Loader2 className="mr-1 h-4 w-4 animate-spin" />
              ) : (
                <Brain className="mr-1 h-4 w-4" />
              )}
              Train
            </Button>
          </div>
        </div>
      </div>

      {pending && (
        <div className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> ML job running — polling every 2s…
        </div>
      )}

      {result && !pending && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
            <h4 className="mb-4 text-sm font-semibold text-zinc-200">Classification scores</h4>
            {result.status !== "done" ? (
              <p className="text-sm text-red-400">Job failed — see the Jobs tab for details.</p>
            ) : accuracy == null && precision == null && recall == null && f1 == null ? (
              <PrettyJson data={result.result} />
            ) : (
              <div className="space-y-4">
                <ScoreBar label="Accuracy" value={accuracy} />
                <ScoreBar label="Precision" value={precision} />
                <ScoreBar label="Recall" value={recall} />
                <ScoreBar label="F1" value={f1} />
              </div>
            )}
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
            <h4 className="mb-4 text-sm font-semibold text-zinc-200">Feature importance</h4>
            {sortedImportance.length === 0 ? (
              <p className="text-xs text-zinc-500">No feature importance in the result payload.</p>
            ) : (
              <div className="space-y-2.5">
                {sortedImportance.map(([k, v]) => (
                  <div key={k}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="text-zinc-400">{k}</span>
                      <span className="font-mono tabular-nums text-zinc-300">{fmtNum(v, 4)}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-zinc-800">
                      <div
                        className={cn(
                          "h-full rounded-full",
                          v >= 0 ? "bg-sky-500/70" : "bg-red-500/70"
                        )}
                        style={{ width: `${Math.min(100, (Math.abs(v) / maxImp) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {!result && !pending && (
        <EmptyState
          icon={<Brain className="h-6 w-6" />}
          title="No model trained yet"
          hint="Train a classifier on factor features — accuracy, precision, recall and feature importance show up here."
        />
      )}
    </div>
  );
}

/* ---------------------------- optimizer tab ------------------------ */

const OBJECTIVE_KEYS = ["objective", "score", "sharpe", "return_pct", "value"];

function OptimizerTab({
  pending,
  result,
  createAndRun,
  busy,
}: {
  pending: boolean;
  result: QuantJob | null;
  createAndRun: (kind: QuantJobKind, params: Record<string, unknown>) => Promise<boolean>;
  busy: boolean;
}) {
  const [grid, setGrid] = useState(PARAM_DEFAULTS.optimize);

  const run = async () => {
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(grid) as Record<string, unknown>;
    } catch {
      toast.error("Param grid is not valid JSON — fix and retry");
      return;
    }
    await createAndRun("optimize", parsed);
  };

  let rows: Array<Record<string, number | string>> | null = null;
  let objectiveKey: string | null = null;
  if (result?.status === "done") {
    rows = pickRows(result.result, ["results", "grid", "trials", "combinations"]);
    if (rows) {
      objectiveKey = OBJECTIVE_KEYS.find((k) => rows != null && k in rows[0]) ?? null;
      if (objectiveKey) {
        rows = [...rows].sort((a, b) => Number(b[objectiveKey!]) - Number(a[objectiveKey!]));
      }
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-200">
          <SlidersHorizontal className="h-4 w-4 text-amber-400" /> Parameter grid optimizer
        </h3>
        <JsonEditor value={grid} onChange={setGrid} rows={10} />
        <div className="mt-3">
          <Button
            onClick={run}
            disabled={busy || pending}
            className="bg-amber-500 text-zinc-950 hover:bg-amber-400"
          >
            {busy || pending ? (
              <Loader2 className="mr-1 h-4 w-4 animate-spin" />
            ) : (
              <SlidersHorizontal className="mr-1 h-4 w-4" />
            )}
            Run optimizer
          </Button>
        </div>
      </div>

      {pending && (
        <div className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Optimizer sweeping the grid — polling every 2s…
        </div>
      )}

      {result && !pending && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <h4 className="mb-3 text-sm font-semibold text-zinc-200">
            Results {objectiveKey ? `(sorted by ${objectiveKey})` : ""}
          </h4>
          {result.status !== "done" ? (
            <p className="text-sm text-red-400">Job failed — see the Jobs tab for details.</p>
          ) : rows && rows.length > 0 ? (
            <div className="max-h-80 overflow-auto rounded-lg border border-zinc-800">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-zinc-900">
                  <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wider text-zinc-500">
                    {Object.keys(rows[0]).map((k) => (
                      <th key={k} className="px-3 py-2 font-medium">
                        {k}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr
                      key={i}
                      className={cn(
                        "border-b border-zinc-800/50 last:border-0",
                        i === 0 && "bg-amber-500/5"
                      )}
                    >
                      {Object.keys(rows![0]).map((k) => {
                        const v = r[k];
                        return (
                          <td
                            key={k}
                            className={cn(
                              "px-3 py-2 font-mono text-xs tabular-nums",
                              k === objectiveKey ? "font-semibold text-amber-300" : "text-zinc-300"
                            )}
                          >
                            {typeof v === "number" ? fmtNum(v, 2) : v == null ? "—" : String(v)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <PrettyJson data={result.result} />
          )}
        </div>
      )}
    </div>
  );
}

/* ------------------------------ main view -------------------------- */

export function QuantView() {
  const [jobs, setJobs] = useState<QuantJob[] | null>(null);
  const [catalog, setCatalog] = useState<FactorDef[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [finished, setFinished] = useState<QuantJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    const res = await api.get<QuantJob[] | { items?: QuantJob[] }>("quant/jobs");
    if (res.ok) setJobs(asList<QuantJob>(res.data));
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load, reloadKey]);

  useEffect(() => {
    let alive = true;
    (async () => {
      const res = await api.get<{ factors?: FactorDef[] } | FactorDef[]>("quant/factors/catalog");
      if (!alive) return;
      if (res.ok) {
        const data = res.data;
        const list = Array.isArray(data) ? data : data?.factors ?? [];
        setCatalog(list);
      }
      setCatalogLoading(false);
    })();
    return () => {
      alive = false;
    };
  }, []);

  const createAndRun = useCallback(
    async (kind: QuantJobKind, params: Record<string, unknown>): Promise<boolean> => {
      setBusy(true);
      const res = await api.post<QuantJob>("quant/jobs", { kind, params });
      if (!res.ok || !res.data?.id) {
        setBusy(false);
        toast.error("Job create failed");
        return false;
      }
      const job = res.data;
      setJobs((prev) => [job, ...(prev ?? [])]);
      const run = await api.post(`quant/jobs/${job.id}/run`);
      setBusy(false);
      if (!run.ok) {
        toast.error("Failed to start the job");
        return false;
      }
      toast.success(`${kind} job queued`);
      setPendingId(job.id);
      setFinished(null);
      return true;
    },
    []
  );

  // poll every 2s while the pending job runs
  useEffect(() => {
    if (!pendingId) return;
    const t = setInterval(async () => {
      const res = await api.get<QuantJob[] | { items?: QuantJob[] }>("quant/jobs");
      if (!res.ok) return;
      const list = asList<QuantJob>(res.data);
      setJobs(list);
      const job = list.find((j) => j.id === pendingId);
      if (job && (job.status === "done" || job.status === "failed")) {
        setPendingId(null);
        setFinished(job);
        if (job.status === "failed") toast.error("Quant job failed");
        else toast.success("Quant job finished");
      }
    }, 2000);
    return () => clearInterval(t);
  }, [pendingId]);

  const pendingJob = jobs?.find((j) => j.id === pendingId) ?? null;
  const finishedOf = (kind: QuantJobKind): QuantJob | null =>
    finished && finished.kind === kind ? finished : null;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Quant Research"
        sub="Factor analysis, pairs trading studies, ML training and parameter optimization"
        icon={<Sigma className="h-5 w-5" />}
        action={
          <span className="rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-500">
            {jobs?.length ?? 0} jobs
          </span>
        }
      />

      <Tabs defaultValue="jobs">
        <TabsList className="bg-zinc-900">
          <TabsTrigger value="jobs">Jobs</TabsTrigger>
          <TabsTrigger value="factors">Factors</TabsTrigger>
          <TabsTrigger value="pairs">Pairs</TabsTrigger>
          <TabsTrigger value="ml">ML</TabsTrigger>
          <TabsTrigger value="optimizer">Optimizer</TabsTrigger>
        </TabsList>
        <TabsContent value="jobs" className="mt-4">
          <JobsTab
            jobs={jobs ?? []}
            loading={jobs === null}
            createAndRun={createAndRun}
            busy={busy}
            reload={() => {
              load();
              setReloadKey((k) => k + 1);
            }}
          />
        </TabsContent>
        <TabsContent value="factors" className="mt-4">
          <FactorsTab
            catalog={catalog}
            catalogLoading={catalogLoading}
            pending={pendingJob?.kind === "factors"}
            result={finishedOf("factors")}
            createAndRun={createAndRun}
            busy={busy}
          />
        </TabsContent>
        <TabsContent value="pairs" className="mt-4">
          <PairsTab />
        </TabsContent>
        <TabsContent value="ml" className="mt-4">
          <MLTab
            pending={pendingJob?.kind === "ml"}
            result={finishedOf("ml")}
            createAndRun={createAndRun}
            busy={busy}
          />
        </TabsContent>
        <TabsContent value="optimizer" className="mt-4">
          <OptimizerTab
            pending={pendingJob?.kind === "optimize"}
            result={finishedOf("optimize")}
            createAndRun={createAndRun}
            busy={busy}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
