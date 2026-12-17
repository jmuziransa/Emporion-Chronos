"use client";

/**
 * The terminal (Plan §35) — the chart, the ticket, the panels, the watch
 * list, the kill switch, and the layouts, on one calm screen.
 *
 * The screen reads state; it never guesses it (§35.4): bars, quotes,
 * positions, orders, journal and alerts all come from the platform's
 * honest sources, with their confidence words visible.
 */

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import ChartCanvas, { Bar as ChartBar } from "@/components/ChartCanvas";
import Ticket from "@/components/Ticket";
import { AlertFeed, JournalPanel, OrdersPanel, PositionsPanel } from "@/components/Panels";
import Watchlist from "@/components/Watchlist";
import KillSwitchWidget from "@/components/KillSwitchWidget";
import LayoutManager, { TerminalLayout, useLayout } from "@/components/LayoutManager";
import { api } from "@/lib/api";

export default function TerminalPage() {
  const router = useRouter();
  const [layout, updateLayout] = useLayout();
  const [accounts, setAccounts] = useState<any[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [symbol, setSymbol] = useState("EURUSD");
  const [bars, setBars] = useState<ChartBar[]>([]);
  const [barsSource, setBarsSource] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [ready, setReady] = useState(false);

  const account = accounts.find((a) => a.id === accountId) ?? null;

  // accounts — an empty platform goes to onboarding (§35.1's paper-first flow)
  useEffect(() => {
    api.get("/api/accounts").then((rows) => {
      if (!rows.length) {
        router.push("/onboarding");
        return;
      }
      setAccounts(rows);
      const saved = Number(window.localStorage.getItem("emporion.account"));
      setAccountId(rows.some((a: any) => a.id === saved) ? saved : rows[0].id);
      setReady(true);
    }).catch(() => {});
  }, [router]);

  // the chart's bars — honest: empty shows empty
  const loadBars = useCallback(async () => {
    try {
      const body = await api.get(
        `/api/market/bars?symbol=${symbol}&timeframe=${layout.timeframe}&limit=400`);
      setBars(body.bars);
      setBarsSource(body.source);
    } catch {
      setBars([]);
    }
  }, [symbol, layout.timeframe]);

  useEffect(() => {
    if (!ready) return;
    loadBars();
    const t = setInterval(loadBars, 5000);
    return () => clearInterval(t);
  }, [ready, loadBars]);

  function pickAccount(id: number) {
    setAccountId(id);
    window.localStorage.setItem("emporion.account", String(id));
    setRefreshKey((k) => k + 1);
  }

  if (!ready) {
    return <div className="center-screen faint">loading the terminal…</div>;
  }

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>

        <select style={{ width: 180 }} value={accountId ?? ""} onChange={(e) => pickAccount(Number(e.target.value))}>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>{a.label} — {a.venue}</option>
          ))}
        </select>

        {account && (
          <>
            {/* §44.9: the environment is prominent, never buried */}
            <span className={`badge env-${account.environment}`}>{account.environment.toUpperCase()}</span>
            <span className="mono dim">
              ${(account.equity ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </span>
            {!account.attestations?.api_enabled && (
              <span className="badge" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}>
                read-only — attest to trade
              </span>
            )}
          </>
        )}

        <span className="spacer" />
        <LayoutManager layout={layout} onUpdate={(patch: Partial<TerminalLayout>) => updateLayout(patch)} />
        <a href="/replay" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>replay</a>
        <a href="/library" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>library</a>
        <a href="/community" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>community</a>
        <a href="/lab" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>lab</a>
        <a href="/analysis" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>analysis</a>
        <a href="/competitions" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>competitions</a>
        <a href="/copiers" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>
          copiers →
        </a>
      </div>

      <div className="terminal">
        {/* watchlist */}
        {layout.leftOpen && (
          <section className="panel">
            <header>Watchlist</header>
            <div className="panel-body">
              <Watchlist selected={symbol} onSelect={setSymbol} />
            </div>
          </section>
        )}

        {/* the chart */}
        <section className="panel">
          <div style={{ flex: 1, minHeight: 0 }}>
            <ChartCanvas
              bars={bars}
              symbol={symbol}
              timeframe={layout.timeframe}
              onTimeframe={(tf) => updateLayout({ timeframe: tf })}
            />
          </div>
          <footer className="faint" style={{ padding: "4px 10px", borderTop: "1px solid var(--border)", fontSize: 11 }}>
            {bars.length} {layout.timeframe} bars · source: {barsSource || "—"}
          </footer>
        </section>

        {/* ticket + panels */}
        <section style={{ display: "flex", flexDirection: "column", gap: 8, minHeight: 0 }}>
          <div className="panel" style={{ flex: "0 0 auto" }}>
            <header>Ticket</header>
            <div className="panel-body">
              {accountId && (
                <Ticket accountId={accountId} symbol={symbol}
                        onPlaced={() => setRefreshKey((k) => k + 1)} />
              )}
            </div>
          </div>

          <div className="panel" style={{ flex: "0 0 auto" }}>
            <header>Kill switch</header>
            <div className="panel-body">
              <KillSwitchWidget accountId={accountId}
                                onChanged={() => setRefreshKey((k) => k + 1)} />
            </div>
          </div>

          <div className="panel" style={{ flex: 1, minHeight: 200 }}>
            <header>
              <div className="tabs">
                {(["positions", "orders", "journal", "alerts"] as const).map((tab) => (
                  <button key={tab} className={layout.rightTab === tab ? "active" : ""}
                          onClick={() => updateLayout({ rightTab: tab })}>{tab}</button>
                ))}
              </div>
            </header>
            <div className="panel-body">
              {layout.rightTab === "positions" && accountId && (
                <PositionsPanel accountId={accountId} refreshKey={refreshKey} />
              )}
              {layout.rightTab === "orders" && accountId && (
                <OrdersPanel accountId={accountId} refreshKey={refreshKey} />
              )}
              {layout.rightTab === "journal" && accountId && <JournalPanel accountId={accountId} />}
              {layout.rightTab === "alerts" && <AlertFeed />}
            </div>
          </div>
        </section>
      </div>
    </>
  );
}
