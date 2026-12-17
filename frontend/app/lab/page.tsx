"use client";

/**
 * The Strategy Lab (Plan §36, §52) — the no-code builder, the honest
 * backtest, the optimizer with its fragility radius, and the walk-forward
 * folds, on one screen over the record's real bars.
 *
 * Everything the lab shows is labeled: simulated truth (§55.6), the bar
 * count it ran on, the source of those bars, and the hash of the result
 * — what changed between two runs is a question the hash answers.
 */

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

import AppShell from "@/components/AppShell";
const TIMEFRAMES = ["M1", "M5", "M15", "H1", "H4", "D1"];

type Tab = "builder" | "backtest" | "optimizer" | "walkforward";

export default function LabPage() {
  const [tab, setTab] = useState<Tab>("builder");
  const [symbol, setSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("M1");

  // the block spec (§36.3) — the same JSON the bots run and the
  // marketplace lists
  const [spec, setSpec] = useState({ kind: "sma_cross", fast: 3, slow: 8, qty: 0.1 });
  const [instruments, setInstruments] = useState<string[]>([]);

  const [pine, setPine] = useState<string | null>(null);
  const [backtest, setBacktest] = useState<any>(null);
  // §53's studio view: every run lands in the backtests list (the
  // references' Version | ROI | Max DD | Inst. | Actions table) — the
  // selected run's detail renders below it
  const [runs, setRuns] = useState<any[]>([]);
  const [selectedRun, setSelectedRun] = useState<any>(null);
  const [optimized, setOptimized] = useState<any>(null);
  const [wf, setWf] = useState<any>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get("/api/market/instruments").then((rows) => {
      setInstruments(rows.map((r: any) => r.symbol));
      if (rows.length) setSymbol((s) => (rows.some((r: any) => r.symbol === s) ? s : rows[0].symbol));
    }).catch(() => {});
  }, []);

  const run = useCallback(async (name: string, fn: () => Promise<void>) => {
    setBusy(name);
    setError(null);
    try {
      await fn();
    } catch (err) {
      if (err instanceof ApiError) {
        const detail = err.detail?.detail ?? err.detail;
        setError(typeof detail === "string" ? detail : JSON.stringify(detail));
      } else {
        setError(String(err));
      }
    } finally {
      setBusy(null);
    }
  }, []);

  const specJson = () => ({ name: `lab-${spec.kind}`, timeframe, ...spec,
                            entry: { when: [{ ...spec }] },
                            exit: { when: [{ ...spec }] }, risk: { qty: spec.qty } });

  return (
    <AppShell nav="lab" topbar={<>
        <strong>strategy lab</strong>
        <span className="spacer" /></>}>

      <div style={{ padding: 12, maxWidth: 980, margin: "0 auto" }}>
        {/* the run bar */}
        <div className="panel" style={{ marginBottom: 12 }}>
          <div className="panel-body" style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
            <div style={{ width: 140 }}>
              <label className="faint" style={{ display: "block", fontSize: 10 }}>Symbol</label>
              <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} list="instruments" />
              <datalist id="instruments">
                {instruments.map((s) => <option key={s} value={s} />)}
              </datalist>
            </div>
            <div style={{ width: 100 }}>
              <label className="faint" style={{ display: "block", fontSize: 10 }}>Timeframe</label>
              <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
                {TIMEFRAMES.map((tf) => <option key={tf}>{tf}</option>)}
              </select>
            </div>
            <div style={{ width: 90 }}>
              <label className="faint" style={{ display: "block", fontSize: 10 }}>Fast</label>
              <input type="number" value={spec.fast} min={1}
                     onChange={(e) => setSpec({ ...spec, fast: Number(e.target.value) })} />
            </div>
            <div style={{ width: 90 }}>
              <label className="faint" style={{ display: "block", fontSize: 10 }}>Slow</label>
              <input type="number" value={spec.slow} min={2}
                     onChange={(e) => setSpec({ ...spec, slow: Number(e.target.value) })} />
            </div>
            <div style={{ width: 90 }}>
              <label className="faint" style={{ display: "block", fontSize: 10 }}>Qty (lots)</label>
              <input type="number" step="0.01" value={spec.qty}
                     onChange={(e) => setSpec({ ...spec, qty: Number(e.target.value) })} />
            </div>

            <button className="primary" disabled={busy !== null}
                    onClick={() => run("backtest", async () => {
                      const result = await api.post("/api/strategies/backtest",
                        { symbol, timeframe, spec, limit: 400 });
                      setBacktest(result);
                      const entry = { ...result, instrument: symbol, run_no: runs.length + 1,
                                      at: new Date().toISOString() };
                      setRuns((all) => [entry, ...all]);
                      setSelectedRun(entry);
                      setTab("backtest");
                    })}>
              {busy === "backtest" ? "running…" : "Backtest"}
            </button>
            <button disabled={busy !== null}
                    onClick={() => run("optimize", async () => {
                      setOptimized(await api.post("/api/strategies/optimize", {
                        symbol, timeframe, qty: spec.qty,
                        grid: { fast: [2, 3, 4, 5], slow: [6, 8, 10, 12] },
                      }));
                      setTab("optimizer");
                    })}>
              {busy === "optimize" ? "searching…" : "Optimize"}
            </button>
            <button disabled={busy !== null}
                    onClick={() => run("wf", async () => {
                      setWf(await api.post("/api/strategies/walk-forward", {
                        symbol, timeframe, qty: spec.qty,
                        grid: { fast: [2, 3], slow: [6, 8] },
                      }));
                      setTab("walkforward");
                    })}>
              {busy === "wf" ? "cutting folds…" : "Walk-forward"}
            </button>
            <button disabled={busy !== null}
                    onClick={() => run("pine", async () => {
                      const out = await api.post("/api/strategies/compile/pine", specJson());
                      setPine(out.source);
                      setTab("builder");
                    })}>
              View Pine
            </button>
          </div>
        </div>

        {error && (
          <div className="verdict rejected" style={{ marginBottom: 12 }}>✕ {error}</div>
        )}

        <div className="panel">
          <header>
            <div className="tabs">
              {([["builder", "Builder"], ["backtest", "Backtest"],
                 ["optimizer", "Optimizer"], ["walkforward", "Walk-forward"]] as const).map(
                ([t, label]) => (
                  <button key={t} className={tab === t ? "active" : ""}
                          onClick={() => setTab(t)}>{label}</button>
                ))}
            </div>
          </header>
          <div className="panel-body">
            {tab === "builder" && (
              <div>
                <p className="dim">
                  The block spec is the platform's portable strategy: the same JSON the bot
                  pool runs, the marketplace lists, and the converter emits as Pine v5/v6
                  (D4) or an MQL5 EA — one spec, every surface, no drift.
                </p>
                <pre className="mono" style={{
                  background: "var(--bg-panel-2)", padding: 10, borderRadius: 4,
                  overflowX: "auto", fontSize: 11.5,
                }}>{JSON.stringify(specJson(), null, 2)}</pre>
                {pine && (
                  <>
                    <p className="dim" style={{ marginTop: 12 }}>Generated Pine (the SPEC header is the round-trip contract, §36.5):</p>
                    <pre className="mono" style={{
                      background: "var(--bg-panel-2)", padding: 10, borderRadius: 4,
                      overflowX: "auto", fontSize: 11.5, maxHeight: 300,
                    }}>{pine}</pre>
                  </>
                )}
              </div>
            )}

            {tab === "backtest" && !backtest && (
              <div className="empty">run a backtest — no lookahead, every cost paid (§52)</div>
            )}
            {tab === "backtest" && runs.length > 0 && (
              <div style={{ marginBottom: 12 }}>
                <div className="dim" style={{ marginBottom: 6 }}>Backtests</div>
                <table className="grid">
                  <thead>
                    <tr><th>Run</th><th>ROI %</th><th>Max DD %</th><th>Inst.</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {runs.map((r: any) => (
                      <tr key={r.run_no}
                          style={{ cursor: "pointer" }}
                          className={selectedRun?.run_no === r.run_no ? "selected" : ""}
                          onClick={() => setSelectedRun(r)}>
                        <td className="mono">#{r.run_no}</td>
                        <td className={r.stats.total_return_pct >= 0 ? "up" : "down"}>
                          {r.stats.total_return_pct}
                        </td>
                        <td className="faint">{r.stats.max_drawdown_pct}</td>
                        <td>{r.instrument}</td>
                        <td className="faint" style={{ fontSize: 11 }}>
                          {r.stats.trades} trades · {r.at.slice(11, 19)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {tab === "backtest" && (selectedRun ?? backtest) && (
              <div>
                <div style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
                  <span className="badge lbl-simulated">{(selectedRun ?? backtest).truth_label}</span>
                  <span className="badge">{(selectedRun ?? backtest).bars} bars · {(selectedRun ?? backtest).source}</span>
                  <span className="badge mono">{(selectedRun ?? backtest).content_hash.slice(0, 16)}…</span>
                </div>
                <table className="grid">
                  <tbody>
                    {["total_return_pct", "max_drawdown_pct", "trades", "win_rate_pct",
                      "profit_factor", "costs_paid", "final_equity"].map((k) => (
                      <tr key={k}>
                        <td className="faint">{k.replace(/_/g, " ")}</td>
                        <td>{String((selectedRun ?? backtest).stats[k])}</td>
                      </tr>
                      ))}
                  </tbody>
                </table>
                <p className="dim" style={{ marginTop: 12 }}>Equity curve:</p>
                <EquitySparkline curve={(selectedRun ?? backtest).equity_curve} />
                {(selectedRun ?? backtest).trades?.length > 0 && (
                  <>
                    <p className="dim" style={{ marginTop: 12 }}>
                      First trades (MAE/MFE recorded per trade, §52):
                    </p>
                    <table className="grid">
                      <thead><tr><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>P&L</th><th>MAE</th><th>MFE</th></tr></thead>
                      <tbody>
                        {(selectedRun ?? backtest).trades.slice(0, 8).map((t: any, i: number) => (
                          <tr key={i}>
                            <td className={t.side === "buy" ? "up" : "down"}>{t.side}</td>
                            <td>{t.qty.toFixed(2)}</td>
                            <td>{t.entry_price.toFixed(5)}</td>
                            <td>{t.exit_price?.toFixed(5) ?? "—"}</td>
                            <td className={t.pnl >= 0 ? "up" : "down"}>{t.pnl.toFixed(2)}</td>
                            <td className="faint">{t.mae.toFixed(5)}</td>
                            <td className="faint">{t.mfe.toFixed(5)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </>
                )}
              </div>
            )}

            {tab === "optimizer" && !optimized && (
              <div className="empty">run the optimizer — the fragility radius decides which peaks are real (§36.2)</div>
            )}
            {tab === "optimizer" && optimized && (
              <div>
                <div style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
                  <span className="badge lbl-simulated">{optimized.truth_label}</span>
                  <span className={`badge ${optimized.fragile ? "env-live" : "env-paper"}`}>
                    {optimized.fragile ? "fragile peak" : "robust peak"}
                  </span>
                  <span className="badge">best {optimized.best_score.toFixed(2)}</span>
                </div>
                <table className="grid">
                  <thead><tr><th>Parameter</th><th>Best</th><th>Fragility radius (grid steps)</th></tr></thead>
                  <tbody>
                    {Object.entries(optimized.best_params).map(([k, v]) => (
                      <tr key={k}>
                        <td>{k}</td><td>{String(v)}</td>
                        <td className={(optimized.fragility[k] ?? 0) < 1 ? "error" : "up"}>
                          {optimized.fragility[k]}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="dim" style={{ marginTop: 10 }}>
                  A radius of 0 means one grid step collapses the score — §36.2's knife
                  edge, flagged however good the headline number looks.
                </p>
                <table className="grid" style={{ marginTop: 10 }}>
                  <thead><tr><th>fast</th><th>slow</th><th>score</th></tr></thead>
                  <tbody>
                    {optimized.scores.slice(0, 10).map((s: any, i: number) => (
                      <tr key={i}>
                        <td>{s.params.fast}</td><td>{s.params.slow}</td>
                        <td className={i === 0 ? "up" : ""}>{s.score.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {tab === "walkforward" && !wf && (
              <div className="empty">cut the folds — the optimizer never sees the out-of-sample slice (§52.4)</div>
            )}
            {tab === "walkforward" && wf && (
              <div>
                <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
                  <span className="badge lbl-simulated">{wf.truth_label}</span>
                  <span className="badge">{wf.folds} OOS-only folds</span>
                  <span className="badge">
                    mean {wf.aggregate.mean_return_pct}% · worst {wf.aggregate.worst_fold_pct}%
                  </span>
                </div>
                <table className="grid">
                  <thead><tr><th>Fold</th><th>OOS bars</th><th>Return %</th><th>Max DD %</th><th>Trades</th></tr></thead>
                  <tbody>
                    {wf.per_fold.map((f: any, i: number) => (
                      <tr key={i}>
                        <td>{i + 1}</td><td>{f.bars}</td>
                        <td className={f.total_return_pct >= 0 ? "up" : "down"}>{f.total_return_pct}</td>
                        <td className="faint">{f.max_drawdown_pct}</td>
                        <td>{f.trades}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}

function EquitySparkline({ curve }: { curve: number[] }) {
  if (!curve?.length) return <div className="empty">no equity points</div>;
  const w = 900, h = 120;
  const lo = Math.min(...curve), hi = Math.max(...curve);
  const span = hi - lo || 1;
  const points = curve.map((e, i) => {
    const x = (i / (curve.length - 1)) * w;
    const y = h - ((e - lo) / span) * (h - 8) - 4;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  const up = curve[curve.length - 1] >= curve[0];
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: 120, background: "var(--bg-panel-2)", borderRadius: 4 }}>
      <polyline fill="none" stroke={up ? "#26a69a" : "#ef5350"} strokeWidth="1.6" points={points} />
    </svg>
  );
}
