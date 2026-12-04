"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { api, fmtNum, fmtPct } from "@/lib/api";
import { SkeletonRows, StatusBadge } from "@/components/emporion/bits";
import {
  DrawdownChart,
  EmptyState,
  EquityChart,
  MetricGrid,
  SectionHeader,
  TradesTable,
  asList,
  shortTs,
  type EquityPoint,
  type TradeRow,
} from "@/components/emporion/v3/bits";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { toast } from "sonner";
import { Beaker, Loader2, Play, Plus, RefreshCw, ShieldCheck, XCircle } from "lucide-react";

/* ------------------------------ types ------------------------------ */
/* Match the backtests API contracts exactly. */

type BacktestStatus = "queued" | "running" | "done" | "failed";

interface BacktestItem {
  id: string;
  name: string;
  symbol: string;
  timeframe: string;
  status: BacktestStatus;
  metrics: Record<string, number> | null;
  created_at: string;
}

interface BacktestMetrics {
  total_return_pct?: number;
  sharpe?: number;
  sortino?: number;
  max_drawdown_pct?: number;
  win_rate?: number;
  profit_factor?: number;
  trades_count?: number;
  expectancy?: number;
  [key: string]: number | undefined;
}

interface WalkForwardRow {
  [key: string]: number | string;
}

interface BacktestResult {
  metrics: BacktestMetrics;
  robustness?: {
    monte_carlo?: { p5: number; p50: number; p95: number };
    walk_forward?: WalkForwardRow[];
  };
}

interface BacktestDetail {
  result: BacktestResult | null;
  equity: EquityPoint[];
  trades: TradeRow[];
}

interface LabStrategyLite {
  id: string;
  name: string;
  kind: string;
}

const SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "XAUUSD", "BTCUSD", "ETHUSD"];
const TIMEFRAMES = ["M5", "M15", "M30", "H1", "H4", "D1"];

/* --------------------------- sub components ------------------------ */

function MonteCarloBars({ mc }: { mc: { p5: number; p50: number; p95: number } }) {
  const entries: Array<[string, number]> = [
    ["p5", mc.p5],
    ["p50", mc.p50],
    ["p95", mc.p95],
  ];
  const max = Math.max(...entries.map(([, v]) => Math.abs(Number(v) || 0)), 1e-9);
  return (
    <div className="space-y-2">
      {entries.map(([k, v]) => {
        const val = Number(v) || 0;
        return (
          <div key={k} className="flex items-center gap-3">
            <span className="w-8 text-xs text-muted-foreground">{k}</span>
            <div className="h-3 flex-1 overflow-hidden rounded bg-accent">
              <div
                className={cn("h-full rounded", val >= 0 ? "bg-emerald-500/70" : "bg-red-500/70")}
                style={{ width: `${Math.min(100, (Math.abs(val) / max) * 100)}%` }}
              />
            </div>
            <span className="w-16 text-right font-mono text-xs tabular-nums text-foreground/80">
              {fmtNum(val, 2)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function WalkForwardTable({ rows }: { rows: WalkForwardRow[] }) {
  if (rows.length === 0) {
    return <p className="text-xs text-muted-foreground">No walk-forward windows returned.</p>;
  }
  const keys = Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  return (
    <div className="max-h-64 overflow-auto rounded-lg border border-border">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-card">
          <tr className="border-b border-border text-left text-xs uppercase tracking-wider text-muted-foreground">
            {keys.map((k) => (
              <th key={k} className="px-3 py-2 font-medium">
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-border/50 last:border-0">
              {keys.map((k) => {
                const v = r[k];
                return (
                  <td key={k} className="px-3 py-2 font-mono text-xs tabular-nums text-foreground/80">
                    {typeof v === "number" ? fmtNum(v, 2) : v == null ? "—" : String(v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ------------------------------ view ------------------------------- */

export function BacktestsView() {
  const [items, setItems] = useState<BacktestItem[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<BacktestDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [labStrategies, setLabStrategies] = useState<LabStrategyLite[]>([]);
  const [newOpen, setNewOpen] = useState(false);
  const [creating, setCreating] = useState(false);

  // new backtest form
  const [name, setName] = useState("");
  const [mode, setMode] = useState<"strategy" | "cross">("cross");
  const [strategyId, setStrategyId] = useState("");
  const [fast, setFast] = useState("5");
  const [slow, setSlow] = useState("20");
  const [symbol, setSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("H1");
  const [engine, setEngine] = useState<"event_driven" | "vectorized">("event_driven");
  const [capital, setCapital] = useState("100000");
  const [spread, setSpread] = useState("2");
  const [commission, setCommission] = useState("1");
  const [slippage, setSlippage] = useState("1");

  const load = useCallback(async () => {
    const res = await api.get<BacktestItem[] | { items?: BacktestItem[] }>("backtests");
    if (res.ok) {
      const list = asList<BacktestItem>(res.data);
      setItems(list);
      setSelectedId((prev) => prev ?? list[0]?.id ?? null);
    }
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    setDetailLoading(true);
    const [r, e, t] = await Promise.all([
      api.get<BacktestResult>(`backtests/${id}/result`),
      api.get<EquityPoint[] | { points?: EquityPoint[] }>(`backtests/${id}/equity`),
      api.get<TradeRow[] | { items?: TradeRow[] }>(`backtests/${id}/trades`),
    ]);
    setDetail({
      result: r.ok ? r.data : null,
      equity: e.ok ? (Array.isArray(e.data) ? e.data : e.data.points ?? []) : [],
      trades: t.ok ? asList<TradeRow>(t.data) : [],
    });
    setDetailLoading(false);
  }, []);

  useEffect(() => {
    load();
    api.get<LabStrategyLite[] | { items?: LabStrategyLite[] }>("lab/strategies").then((res) => {
      if (res.ok) setLabStrategies(asList<LabStrategyLite>(res.data));
    });
  }, [load]);

  const selected = items?.find((i) => i.id === selectedId) ?? null;
  const pending = selected?.status === "queued" || selected?.status === "running";

  // load detail when selection lands on a finished run (once per id)
  const detailLoadedFor = useRef<string | null>(null);
  useEffect(() => {
    if (!selectedId || pending) return;
    if (detailLoadedFor.current === selectedId) return;
    detailLoadedFor.current = selectedId;
    loadDetail(selectedId);
  }, [selectedId, pending, loadDetail]);

  // poll every 2s while the selected run is queued/running
  useEffect(() => {
    if (!selected || !pending) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [selectedId, pending, selected, load]);

  const create = async () => {
    const strategyName = labStrategies.find((s) => s.id === strategyId)?.name;
    const finalName =
      name.trim() ||
      (mode === "cross" ? `Cross ${fast}/${slow} ${symbol}` : strategyName || "Backtest");
    setCreating(true);
    const strategy_ref =
      mode === "strategy"
        ? { kind: "builder" as const, id: strategyId }
        : { kind: "cross" as const, fast: Number(fast), slow: Number(slow) };
    const res = await api.post<BacktestItem>("backtests", {
      name: finalName,
      strategy_ref,
      symbol,
      timeframe,
      config: {
        engine,
        capital: Number(capital),
        spread_bps: Number(spread),
        commission_bps: Number(commission),
        slippage_bps: Number(slippage),
      },
    });
    if (!res.ok || !res.data?.id) {
      setCreating(false);
      toast.error("Backtest create failed");
      return;
    }
    const item = res.data;
    setItems((prev) => [item, ...(prev ?? [])]);
    setSelectedId(item.id);
    setDetail(null);
    const run = await api.post<{ ok: boolean }>(`backtests/${item.id}/run`);
    setCreating(false);
    setNewOpen(false);
    if (run.ok) {
      toast.success("Backtest queued — polling every 2s");
    } else {
      toast.error("Run request failed");
    }
    load();
  };

  const m = detail?.result?.metrics;

  const metricItems = m
    ? [
        {
          label: "Total Return",
          value: fmtPct(m.total_return_pct ?? 0),
          tone: (m.total_return_pct ?? 0) >= 0 ? ("up" as const) : ("down" as const),
        },
        { label: "Sharpe", value: m.sharpe == null ? "—" : fmtNum(m.sharpe, 2) },
        { label: "Sortino", value: m.sortino == null ? "—" : fmtNum(m.sortino, 2) },
        {
          label: "Max Drawdown",
          value: fmtPct(m.max_drawdown_pct ?? 0),
          tone: "down" as const,
        },
        { label: "Win Rate", value: `${fmtNum(m.win_rate ?? 0, 1)}%` },
        { label: "Profit Factor", value: m.profit_factor == null ? "—" : fmtNum(m.profit_factor, 2) },
        { label: "Trades", value: fmtNum(m.trades_count ?? 0, 0) },
        { label: "Expectancy", value: m.expectancy == null ? "—" : fmtNum(m.expectancy, 2) },
      ]
    : [];

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Backtests"
        sub="Historical simulation with engine choice, cost modeling and robustness checks"
        icon={<Beaker className="h-5 w-5" />}
        action={
          <Button onClick={() => setNewOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
            <Plus className="mr-1 h-4 w-4" /> New backtest
          </Button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        {/* runs list */}
        <div className="rounded-xl border border-border bg-card/60 p-3">
          <div className="mb-2 flex items-center justify-between px-1">
            <h3 className="text-sm font-semibold text-foreground/90">Runs</h3>
            <Button size="sm" variant="ghost" className="h-7 px-2" onClick={load}>
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>
          </div>
          {items === null ? (
            <SkeletonRows rows={5} />
          ) : items.length === 0 ? (
            <EmptyState
              icon={<Beaker className="h-6 w-6" />}
              title="No backtests yet"
              hint="Create your first run — pick a lab strategy or a fast/slow cross."
            />
          ) : (
            <div className="max-h-[70vh] space-y-1 overflow-y-auto">
              {items.map((b) => (
                <button
                  key={b.id}
                  onClick={() => {
                    if (b.id === selectedId) return;
                    detailLoadedFor.current = null;
                    setSelectedId(b.id);
                    setDetail(null);
                  }}
                  className={cn(
                    "w-full rounded-lg border px-3 py-2 text-left transition",
                    b.id === selectedId
                      ? "border-amber-500/40 bg-amber-500/5"
                      : "border-border bg-background/50 hover:border-input"
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-foreground/90">{b.name}</span>
                    <StatusBadge status={b.status} />
                  </div>
                  <div className="mt-1 flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      {b.symbol} · {b.timeframe}
                    </span>
                    <span className="font-mono tabular-nums">
                      SR {b.metrics?.sharpe != null ? fmtNum(b.metrics.sharpe, 2) : "—"}
                    </span>
                  </div>
                  <div className="mt-0.5 text-[10px] text-muted-foreground/60">{shortTs(b.created_at)}</div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* detail panel */}
        <div className="space-y-6">
          {!selected ? (
            <EmptyState
              icon={<Beaker className="h-6 w-6" />}
              title="Select a run"
              hint="Pick a backtest on the left to see metrics, equity, trades and robustness."
            />
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card/60 px-4 py-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-semibold text-foreground">{selected.name}</h3>
                    <StatusBadge status={selected.status} />
                  </div>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {selected.symbol} · {selected.timeframe} · created {shortTs(selected.created_at)}
                  </p>
                </div>
                {pending && (
                  <span className="flex items-center gap-2 rounded-md border border-warn/30 bg-warn-soft px-2.5 py-1 text-xs text-warn">
                    <Loader2 className="h-3 w-3 animate-spin" /> running — polling every 2s
                  </span>
                )}
              </div>

              {selected.status === "failed" && (
                <Alert variant="destructive">
                  <XCircle className="h-4 w-4" />
                  <AlertTitle>Backtest failed</AlertTitle>
                  <AlertDescription>
                    The engine reported a failure for this run — check backend logs for details.
                  </AlertDescription>
                </Alert>
              )}

              {pending && !detail && (
                <div className="space-y-3">
                  <SkeletonRows rows={2} />
                  <div className="h-48 animate-pulse rounded-xl bg-card/60" />
                </div>
              )}

              {detailLoading && !detail && <SkeletonRows rows={4} />}

              {detail && !pending && (
                <>
                  {detail.result ? (
                    <>
                      <MetricGrid items={metricItems} />
                      <div className="grid gap-6 xl:grid-cols-2">
                        <div className="rounded-xl border border-border bg-card/60 p-4">
                          <h4 className="mb-3 text-sm font-semibold text-foreground/90">Equity curve</h4>
                          {detail.equity.length >= 2 ? (
                            <EquityChart points={detail.equity} height={220} />
                          ) : (
                            <EmptyState title="No equity points" hint="The run produced no equity series." />
                          )}
                        </div>
                        <div className="rounded-xl border border-border bg-card/60 p-4">
                          <h4 className="mb-3 text-sm font-semibold text-foreground/90">Drawdown</h4>
                          {detail.equity.length >= 2 ? (
                            <DrawdownChart points={detail.equity} height={220} />
                          ) : (
                            <EmptyState title="No drawdown data" />
                          )}
                        </div>
                      </div>

                      <div className="rounded-xl border border-border bg-card/60 p-4">
                        <h4 className="mb-3 text-sm font-semibold text-foreground/90">Trades</h4>
                        <TradesTable trades={detail.trades} />
                      </div>

                      <div className="rounded-xl border border-border bg-card/60 p-4">
                        <h4 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
                          <ShieldCheck className="h-4 w-4 text-warn" /> Robustness
                        </h4>
                        <div className="grid gap-6 lg:grid-cols-2">
                          <div>
                            <p className="mb-2 text-xs uppercase tracking-wider text-muted-foreground">
                              Monte Carlo equity percentiles
                            </p>
                            {detail.result.robustness?.monte_carlo ? (
                              <MonteCarloBars mc={detail.result.robustness.monte_carlo} />
                            ) : (
                              <p className="text-xs text-muted-foreground">No Monte Carlo output.</p>
                            )}
                          </div>
                          <div>
                            <p className="mb-2 text-xs uppercase tracking-wider text-muted-foreground">
                              Walk-forward windows
                            </p>
                            <WalkForwardTable rows={detail.result.robustness?.walk_forward ?? []} />
                          </div>
                        </div>
                      </div>
                    </>
                  ) : (
                    <EmptyState
                      title="No result payload"
                      hint="Result endpoint returned nothing — the run may still be finalizing."
                    />
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>

      {/* new backtest dialog */}
      <Dialog open={newOpen} onOpenChange={setNewOpen}>
        <DialogContent className="max-h-[85vh] max-w-xl overflow-y-auto border-border bg-background">
          <DialogHeader>
            <DialogTitle>New backtest</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Name (optional)</Label>
                <Input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="auto-generated"
                />
              </div>
              <div className="space-y-1.5">
                <Label>Strategy source</Label>
                <Select value={mode} onValueChange={(v) => setMode(v as "strategy" | "cross")}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="cross">MA cross (fast/slow)</SelectItem>
                    <SelectItem value="strategy">Lab strategy</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            {mode === "cross" ? (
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
            ) : (
              <div className="space-y-1.5">
                <Label>Strategy</Label>
                <Select value={strategyId} onValueChange={setStrategyId}>
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Pick a strategy" />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {labStrategies.map((s) => (
                      <SelectItem key={s.id} value={s.id}>
                        {s.name} ({s.kind})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {labStrategies.length === 0 && (
                  <p className="text-xs text-muted-foreground">
                    No lab strategies found — create one in the Strategy Lab first.
                  </p>
                )}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Symbol</Label>
                <Select value={symbol} onValueChange={setSymbol}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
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
                  <SelectContent className="border-border bg-background">
                    {TIMEFRAMES.map((t) => (
                      <SelectItem key={t} value={t}>
                        {t}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label>Engine</Label>
              <Select
                value={engine}
                onValueChange={(v) => setEngine(v as "event_driven" | "vectorized")}
              >
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="border-border bg-background">
                  <SelectItem value="event_driven">Event-driven</SelectItem>
                  <SelectItem value="vectorized">Vectorized</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Capital</Label>
                <Input type="number" value={capital} onChange={(e) => setCapital(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label>Spread (bps)</Label>
                <Input type="number" value={spread} onChange={(e) => setSpread(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label>Commission (bps)</Label>
                <Input
                  type="number"
                  value={commission}
                  onChange={(e) => setCommission(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label>Slippage (bps)</Label>
                <Input
                  type="number"
                  value={slippage}
                  onChange={(e) => setSlippage(e.target.value)}
                />
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setNewOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={create}
              disabled={creating || (mode === "strategy" && !strategyId)}
              className="bg-amber-500 text-zinc-950 hover:bg-primary"
            >
              {creating ? (
                <Loader2 className="mr-1 h-4 w-4 animate-spin" />
              ) : (
                <Play className="mr-1 h-4 w-4" />
              )}
              Create &amp; run
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
