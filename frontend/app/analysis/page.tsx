"use client";

/**
 * Analysis beyond charts (Plan §38) — the screener with its MEASURED
 * budget, the overview's rhythm view with stated formulas, the
 * correlation matrix and volume profile over the archive, and the DOM /
 * tape surfaces that say WHY they are greyed rather than synthesizing
 * data. Nothing is computed client-side; every view states its range.
 */

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

type Tab = "screener" | "overview" | "correlation" | "profile" | "dom";

export default function AnalysisPage() {
  const [tab, setTab] = useState<Tab>("screener");
  const [screener, setScreener] = useState<any>(null);
  const [overview, setOverview] = useState<any>(null);
  const [corrSymbols, setCorrSymbols] = useState("EURUSD,GBPUSD");
  const [corr, setCorr] = useState<any>(null);
  const [profile, setProfile] = useState<any>(null);
  const [profileSymbol, setProfileSymbol] = useState("EURUSD");
  const [dom, setDom] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async (name: string, fn: () => Promise<void>) => {
    setError(null);
    try {
      await fn();
    } catch (err: any) {
      setError(err.message ?? String(err));
    }
  }, []);

  useEffect(() => {
    run("screener", async () => setScreener(
      await api.get("/api/analysis/screener?window=30")));
    run("overview", async () => setOverview(
      await api.get("/api/analysis/overview?window=24")));
  }, [run]);

  useEffect(() => {
    if (tab === "profile" && !profile) {
      run("profile", async () => setProfile(
        await api.get(`/api/analysis/volume-profile?symbol=${profileSymbol}&bins=16`)));
    }
    if (tab === "dom" && !dom) {
      run("dom", async () => setDom(await api.get("/api/analysis/dom?symbol=EURUSD")));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const corrColor = (v: number) => {
    const intensity = Math.min(1, Math.abs(v));
    const alpha = (0.15 + intensity * 0.6).toFixed(2);
    return v >= 0 ? `rgba(79,140,255,${alpha})` : `rgba(239,83,80,${alpha})`;
  };

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <div className="tabs">
          {(["screener", "overview", "correlation", "profile", "dom"] as const).map((t) => (
            <button key={t} className={tab === t ? "active" : ""}
                    onClick={() => setTab(t)}>{t}</button>
          ))}
        </div>
        <span className="spacer" />
        <a href="/" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>← terminal</a>
      </div>

      <div style={{ padding: 12, maxWidth: 980, margin: "0 auto" }}>
        {error && <div className="verdict rejected" style={{ marginBottom: 10 }}>{error}</div>}

        {tab === "screener" && (
          <div className="panel">
            <header>
              Screener
              {screener && (
                <span className="faint">
                  {" "}{screener.symbols} symbols · {screener.elapsed_ms} ms of a {screener.budget_ms} ms budget
                  {screener.within_budget ? " ✓" : " — OVER BUDGET"}
                </span>
              )}
            </header>
            <div className="panel-body">
              {!screener && <div className="empty">loading…</div>}
              {screener && (
                <>
                  <div className="faint" style={{ fontSize: 11, marginBottom: 6 }}>
                    range {screener.sample_range?.first?.slice(0, 16)} → {screener.sample_range?.last?.slice(0, 16)} · window {screener.window} bars
                  </div>
                  <table className="grid">
                    <thead><tr><th>Symbol</th><th>Change %</th><th>Volatility %</th><th>Vol vs avg</th><th>Bars</th></tr></thead>
                    <tbody>
                      {screener.rows.map((r: any) => (
                        <tr key={r.symbol}>
                          <td>{r.symbol}</td>
                          {r.status === "ok" ? (
                            <>
                              <td className={r.change_pct >= 0 ? "up" : "down"}>{r.change_pct.toFixed(3)}</td>
                              <td>{r.volatility_pct.toFixed(3)}</td>
                              <td>{r.volume_vs_avg?.toFixed(2) ?? "—"}</td>
                              <td className="faint">{r.bars}</td>
                            </>
                          ) : (
                            <td colSpan={4} className="faint">{r.status} ({r.bars} bars)</td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </div>
          </div>
        )}

        {tab === "overview" && (
          <div className="panel">
            <header>
              Market overview
              {overview && <span className="faint"> · {overview.refresh_seconds}s refresh — a rhythm view, not live-ticked</span>}
            </header>
            <div className="panel-body">
              {!overview && <div className="empty">loading…</div>}
              {overview && (
                <>
                  <div className="faint" style={{ fontSize: 11, marginBottom: 10 }}>{overview.formula}</div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(110px, 1fr))", gap: 8 }}>
                    {overview.tiles.map((t: any) => (
                      <div key={t.symbol} className="panel" style={{ padding: 8, margin: 0 }}>
                        <div className="mono" style={{ fontWeight: 600 }}>{t.symbol}</div>
                        {t.status === "ok" ? (
                          <div className={t.change_pct >= 0 ? "up" : "down"} style={{ fontSize: 18 }}>
                            {t.change_pct >= 0 ? "+" : ""}{t.change_pct.toFixed(2)}%
                          </div>
                        ) : <div className="faint" style={{ fontSize: 11 }}>{t.status}</div>}
                      </div>
                    ))}
                  </div>
                  {overview.strength_meter && (
                    <div style={{ marginTop: 14 }}>
                      <div className="faint" style={{ fontSize: 11 }}>{overview.strength_meter.formula}</div>
                      <div style={{ display: "flex", gap: 12, marginTop: 6, flexWrap: "wrap" }}>
                        {Object.entries(overview.strength_meter.currencies).map(([c, v]: any) => (
                          <span key={c} className="mono" style={{ fontSize: 13 }}>
                            {c} <span className={v >= 0 ? "up" : "down"}>{v >= 0 ? "+" : ""}{v}%</span>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        )}

        {tab === "correlation" && (
          <div className="panel">
            <header>Correlation matrix (DuckDB over the archive)</header>
            <div className="panel-body">
              <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
                <input value={corrSymbols} onChange={(e) => setCorrSymbols(e.target.value)}
                       placeholder="EURUSD,GBPUSD,USDJPY" style={{ maxWidth: 320 }} />
                <button className="primary" onClick={() =>
                  run("corr", async () => setCorr(await api.get(
                    `/api/analysis/correlation?symbols=${encodeURIComponent(corrSymbols)}`)))}>
                  compute
                </button>
              </div>
              {corr && (
                <table className="grid">
                  <thead><tr><th></th>{corr.symbols.map((s: string) => <th key={s}>{s}</th>)}</tr></thead>
                  <tbody>
                    {corr.matrix.map((row: number[], i: number) => (
                      <tr key={i}>
                        <td>{corr.symbols[i]}</td>
                        {row.map((v: number, j: number) => (
                          <td key={j} style={{ background: i === j ? "transparent" : corrColor(v),
                                              color: Math.abs(v) > 0.55 ? "#fff" : undefined }}>
                            {v.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}

        {tab === "profile" && (
          <div className="panel">
            <header>Volume profile (from recorded bars)</header>
            <div className="panel-body">
              <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
                <input value={profileSymbol} onChange={(e) => setProfileSymbol(e.target.value.toUpperCase())}
                       style={{ maxWidth: 140 }} />
                <button className="primary" onClick={() =>
                  run("profile", async () => setProfile(await api.get(
                    `/api/analysis/volume-profile?symbol=${profileSymbol}&bins=16`)))}>
                  load
                </button>
              </div>
              {profile && (
                <>
                  {profile.profile?.length ? (
                    <>
                      <div className="dim" style={{ fontSize: 11, marginBottom: 6 }}>
                        POC {profile.poc.price_low.toFixed(5)}–{profile.poc.price_high.toFixed(5)} ·
                        value area = ~70% of {profile.sample_count} bars
                      </div>
                      {profile.profile.slice().reverse().map((bin: any, i: number) => {
                        const max = Math.max(...profile.profile.map((b: any) => b.count));
                        const inVa = profile.value_area.some((v: any) => v.price_low === bin.price_low);
                        return (
                          <div key={i} style={{ display: "flex", gap: 8, alignItems: "center", padding: "1px 0" }}>
                            <span className="mono faint" style={{ width: 70, fontSize: 11 }}>
                              {bin.price_low.toFixed(5)}
                            </span>
                            <div style={{
                              width: `${(bin.count / max) * 260}px`,
                              height: 12, background: inVa ? "var(--accent)" : "#2c3444",
                              borderRadius: 2 }} />
                            <span className="mono faint" style={{ fontSize: 11 }}>{bin.count}</span>
                          </div>
                        );
                      })}
                    </>
                  ) : <div className="empty">{profile.note}</div>}
                </>
              )}
            </div>
          </div>
        )}

        {tab === "dom" && (
          <div className="panel">
            <header>DOM &amp; tape — the honesty surfaces</header>
            <div className="panel-body">
              <p className="dim">
                Where a venue does not expose a feed, the platform hides the surface and
                says why (§35.3): no synthesized ladders, no inferred footprints
                presented as venue data.
              </p>
              {dom && (
                <div className="verdict rejected">
                  <span className="rail">{dom.symbol}</span> — {dom.reason}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </>
  );
}
