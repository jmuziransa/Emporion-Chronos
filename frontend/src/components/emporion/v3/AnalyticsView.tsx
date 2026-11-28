"use client";

import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { api, fmtMoney, fmtNum } from "@/lib/api";
import type { PortfolioOverview } from "@/lib/types";
import { EmptyState, ProfitCell, SideTag, SkeletonRows, StatCard } from "../bits";
import { DataChart, Heatmap, Toolbar, itemsOf } from "./shared";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { BookOpenCheck, Grid3x3, LineChart, NotebookPen, Pencil, TrendingDown } from "lucide-react";

/* ------------------------------------------------------------------- types */

interface JournalEntry {
  id: string;
  symbol: string;
  side: string;
  opened_at: string;
  closed_at: string;
  entry_price: number;
  exit_price: number;
  size: number;
  pnl: number;
  r_multiple: number | null;
  mfe: number | null;
  mae: number | null;
  tags: string[];
  notes: string | null;
}

interface EquityPoint {
  ts: string;
  account_id?: string;
  balance: number | null;
  equity: number | null;
}

interface Correlation {
  keys: string[];
  matrix: number[][];
}

/** Pure helper — running drawdown % series from equity points. */
function drawdownRows(
  points: EquityPoint[]
): Array<Record<string, string | number | null>> {
  let peak = -Infinity;
  return points
    .filter((p) => p.equity != null)
    .map((p) => {
      const eq = Number(p.equity);
      peak = Math.max(peak, eq);
      const dd = peak > 0 ? ((peak - eq) / peak) * 100 : 0;
      return {
        t: new Date(p.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        drawdown: Number(dd.toFixed(2)),
      };
    });
}

/* ------------------------------------------------------------------- view */

export function AnalyticsView() {
  const [overview, setOverview] = useState<PortfolioOverview | null>(null);
  const [points, setPoints] = useState<EquityPoint[] | null>(null);
  const [journal, setJournal] = useState<JournalEntry[] | null>(null);
  const [journalMissing, setJournalMissing] = useState(false);
  const [corr, setCorr] = useState<Correlation | null>(null);
  const [corrMissing, setCorrMissing] = useState(false);

  // journal edit dialog
  const [editing, setEditing] = useState<JournalEntry | null>(null);
  const [notesDraft, setNotesDraft] = useState("");
  const [tagsDraft, setTagsDraft] = useState("");
  const [savingNotes, setSavingNotes] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      // v2 endpoints (verified against backend/app/api/analytics.py)
      const [ov, ec] = await Promise.all([
        api.get<PortfolioOverview>("analytics/overview"),
        api.get<{ points: EquityPoint[] }>("analytics/equity-curve?limit=500"),
      ]);
      if (!alive) return;
      if (ov.ok) setOverview(ov.data);
      if (ec.ok) setPoints(Array.isArray(ec.data.points) ? ec.data.points : []);
      // v3 endpoints — may 404 until the analytics engine lands
      const [jr, cr] = await Promise.all([
        api.get<JournalEntry[] | { [k: string]: unknown }>("api/v1/analytics/journal"),
        api.get<Correlation>("api/v1/analytics/correlation"),
      ]);
      if (!alive) return;
      if (jr.ok) {
        setJournal(itemsOf(jr.data, "journal", "entries", "trades"));
      } else {
        setJournalMissing(true);
        setJournal([]);
      }
      if (cr.ok && Array.isArray(cr.data.keys) && Array.isArray(cr.data.matrix)) {
        setCorr(cr.data);
      } else {
        setCorrMissing(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  /* charts data */
  const equityRows: Array<Record<string, string | number | null>> = useMemo(
    () =>
      (points ?? [])
        .filter((p) => p.equity != null)
        .map((p) => ({
          t: new Date(p.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          equity: p.equity,
          balance: p.balance,
        })),
    [points]
  );

  const ddRows: Array<Record<string, string | number | null>> = useMemo(
    () => drawdownRows(points ?? []),
    [points]
  );

  /* journal-derived stats */
  const jStats = (() => {
    const rows = journal ?? [];
    if (!rows.length) return null;
    const wins = rows.filter((r) => Number(r.pnl) > 0);
    const losses = rows.filter((r) => Number(r.pnl) < 0);
    const grossWin = wins.reduce((s, r) => s + Number(r.pnl), 0);
    const grossLoss = Math.abs(losses.reduce((s, r) => s + Number(r.pnl), 0));
    const pf = grossLoss > 0 ? grossWin / grossLoss : grossWin > 0 ? Infinity : 0;
    const expectancy = rows.reduce((s, r) => s + Number(r.pnl ?? 0), 0) / rows.length;
    const rRows = rows.filter((r) => r.r_multiple != null);
    const avgR = rRows.length ? rRows.reduce((s, r) => s + Number(r.r_multiple), 0) / rRows.length : null;
    return { pf, expectancy, avgR, trades: rows.length };
  })();

  const openEdit = (e: JournalEntry) => {
    setEditing(e);
    setNotesDraft(e.notes ?? "");
    setTagsDraft((e.tags ?? []).join(", "));
  };

  const saveNotes = async () => {
    if (!editing) return;
    const tags = tagsDraft
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    setSavingNotes(true);
    const res = await api.patch<JournalEntry>(`api/v1/analytics/journal/${editing.id}`, {
      notes: notesDraft,
      tags,
    });
    setSavingNotes(false);
    if (res.ok) {
      setJournal((prev) =>
        (prev ?? []).map((r) => (r.id === editing.id ? { ...r, notes: notesDraft, tags } : r))
      );
      toast.success("Journal entry updated");
      setEditing(null);
    } else if (res.status === 404) {
      toast.error("Journal API not ready yet — try again once the analytics engine is up");
    } else {
      toast.error("Failed to update journal entry");
    }
  };

  const rTone = (r: number | null) =>
    r == null ? "text-muted-foreground" : r > 0 ? "text-up" : r < 0 ? "text-down" : "text-muted-foreground";

  return (
    <div className="space-y-6">
      <Toolbar
        title="Analytics"
        subtitle="Journal, equity & drawdown curves, correlations and period stats."
      />

      {/* period stats */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {overview === null ? (
          Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-card/60" />
          ))
        ) : (
          <>
            <StatCard
              label="Win Rate"
              value={`${fmtNum(overview.win_rate_pct, 1)}%`}
              sub={`${overview.trades} closed trades`}
              icon={<BookOpenCheck className="h-4 w-4" />}
            />
            <StatCard
              label="Profit Factor"
              value={jStats ? (jStats.pf === Infinity ? "∞" : fmtNum(jStats.pf, 2)) : "—"}
              sub={jStats ? `from ${jStats.trades} journal entries` : "journal pending"}
            />
            <StatCard
              label="Expectancy"
              value={jStats ? fmtMoney(jStats.expectancy) : "—"}
              tone={jStats ? (jStats.expectancy >= 0 ? "up" : "down") : "neutral"}
              sub="avg P/L per trade"
            />
            <StatCard
              label="Avg R"
              value={jStats?.avgR != null ? `${jStats.avgR > 0 ? "+" : ""}${fmtNum(jStats.avgR, 2)}R` : "—"}
              tone={jStats?.avgR != null ? (jStats.avgR >= 0 ? "up" : "down") : "neutral"}
              sub="multiple of initial risk"
            />
          </>
        )}
      </div>

      {/* equity + drawdown */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground/90">
            <LineChart className="h-4 w-4 text-warn" /> Equity Curve
          </h3>
          {points === null ? (
            <SkeletonRows rows={4} />
          ) : equityRows.length >= 2 ? (
            <DataChart
              data={equityRows}
              series={[
                { key: "equity", label: "Equity", color: "#f59e0b", type: "area" },
                { key: "balance", label: "Balance", color: "#38bdf8" },
              ]}
            />
          ) : (
            <EmptyState title="Not enough equity history yet" hint="Snapshots build as accounts sync" />
          )}
        </div>
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground/90">
            <TrendingDown className="h-4 w-4 text-warn" /> Drawdown
          </h3>
          {points === null ? (
            <SkeletonRows rows={4} />
          ) : ddRows.length >= 2 ? (
            <DataChart
              data={ddRows}
              series={[{ key: "drawdown", label: "Drawdown %", color: "#ef4444", type: "area" }]}
              yDomain={[0, "dataMax"]}
            />
          ) : (
            <EmptyState title="No drawdown data yet" hint="Derived from the equity curve" />
          )}
        </div>
      </div>

      {/* journal */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <NotebookPen className="h-4 w-4 text-warn" /> Trade Journal
        </h3>
        <p className="mb-4 text-xs text-muted-foreground">
          Closed trades with R-multiples, MFE/MAE, tags and notes. Click the pencil to annotate.
        </p>
        {journal === null ? (
          <SkeletonRows rows={5} />
        ) : journalMissing ? (
          <EmptyState title="Analytics engine warming up" hint="Journal entries appear once the v3 analytics engine is mounted" />
        ) : journal.length === 0 ? (
          <EmptyState title="No journal entries yet" hint="Close a few trades to populate the journal" />
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead className="text-muted-foreground">Symbol</TableHead>
                  <TableHead className="text-muted-foreground">Side</TableHead>
                  <TableHead className="text-muted-foreground">Closed</TableHead>
                  <TableHead className="text-right text-muted-foreground">Size</TableHead>
                  <TableHead className="text-right text-muted-foreground">Entry</TableHead>
                  <TableHead className="text-right text-muted-foreground">Exit</TableHead>
                  <TableHead className="text-right text-muted-foreground">P/L</TableHead>
                  <TableHead className="text-right text-muted-foreground">R</TableHead>
                  <TableHead className="text-right text-muted-foreground">MFE</TableHead>
                  <TableHead className="text-right text-muted-foreground">MAE</TableHead>
                  <TableHead className="text-muted-foreground">Tags</TableHead>
                  <TableHead className="w-8" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {journal.map((e) => (
                  <TableRow key={e.id} className="border-border">
                    <TableCell className="font-medium text-foreground/90">{e.symbol}</TableCell>
                    <TableCell>
                      <SideTag side={e.side} />
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {e.closed_at ? new Date(e.closed_at).toLocaleDateString() : "—"}
                    </TableCell>
                    <TableCell className="text-right font-mono text-foreground/80">{fmtNum(e.size, 2)}</TableCell>
                    <TableCell className="text-right font-mono text-muted-foreground">{fmtNum(e.entry_price, 4)}</TableCell>
                    <TableCell className="text-right font-mono text-muted-foreground">{fmtNum(e.exit_price, 4)}</TableCell>
                    <TableCell className="text-right">
                      <ProfitCell value={e.pnl} />
                    </TableCell>
                    <TableCell className={`text-right font-mono font-semibold tabular-nums ${rTone(e.r_multiple)}`}>
                      {e.r_multiple != null ? `${e.r_multiple > 0 ? "+" : ""}${fmtNum(e.r_multiple, 2)}R` : "—"}
                    </TableCell>
                    <TableCell className="text-right font-mono text-up/80">
                      {e.mfe != null ? fmtNum(e.mfe, 2) : "—"}
                    </TableCell>
                    <TableCell className="text-right font-mono text-down/80">
                      {e.mae != null ? fmtNum(e.mae, 2) : "—"}
                    </TableCell>
                    <TableCell>
                      <div className="flex max-w-48 flex-wrap gap-1">
                        {(e.tags ?? []).slice(0, 3).map((t) => (
                          <span
                            key={t}
                            className="rounded border border-input bg-card px-1.5 py-0.5 text-[10px] text-muted-foreground"
                          >
                            {t}
                          </span>
                        ))}
                        {(e.tags ?? []).length > 3 && (
                          <span className="text-[10px] text-muted-foreground/60">+{e.tags.length - 3}</span>
                        )}
                      </div>
                    </TableCell>
                    <TableCell>
                      <button onClick={() => openEdit(e)} className="text-muted-foreground hover:text-warn" aria-label="edit notes">
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>

      {/* correlation */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Grid3x3 className="h-4 w-4 text-warn" /> Strategy Correlation
        </h3>
        <p className="mb-4 text-xs text-muted-foreground">Pairwise correlation of strategy returns (−1 … +1).</p>
        {corr === null ? (
          corrMissing ? (
            <EmptyState title="Analytics engine warming up" hint="The correlation matrix lands with the v3 analytics engine" />
          ) : (
            <SkeletonRows rows={3} />
          )
        ) : (
          <Heatmap keys={corr.keys} matrix={corr.matrix} />
        )}
      </div>

      {/* journal edit dialog */}
      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent className="border-border bg-background">
          <DialogHeader>
            <DialogTitle>Journal — {editing?.symbol}</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Notes</Label>
              <Textarea
                value={notesDraft}
                onChange={(e) => setNotesDraft(e.target.value)}
                placeholder="What was the setup? What would you do differently?"
                className="min-h-24 border-border bg-background text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Tags (comma separated)</Label>
              <Input
                value={tagsDraft}
                onChange={(e) => setTagsDraft(e.target.value)}
                placeholder="breakout, news, a-setup"
                className="border-border bg-background text-sm"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditing(null)} className="border-border bg-card">
              Cancel
            </Button>
            <Button onClick={saveNotes} disabled={savingNotes} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              {savingNotes ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
