"use client";

/**
 * The terminal (Plan §35, after the TradeLocker references) — the left
 * rail carries the navigation, so the top of the screen is the account's
 * analytics: environment badge (§44.9 — prominent, never buried), the
 * record's own balance/equity/open positions, the read-only warning when
 * attestations are missing. The chart owns the middle: a drawing rail
 * (§35.6), the chart, and the floating one-click ticket. Positions,
 * orders, journal and alerts live in the bottom strip with tabs, the
 * way the references put them.
 *
 * The screen reads state; it never guesses it (§35.4): bars, quotes,
 * positions, orders, journal and alerts all come from the platform's
 * honest sources, with their confidence words visible. The stats block
 * shows only what the record holds — no guessed margin or floating P&L
 * until the venue reports a mark.
 */

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AppShell from "@/components/AppShell";
import ChartCanvas, { Bar as ChartBar, Drawing } from "@/components/ChartCanvas";
import DrawingRail, { Tool } from "@/components/DrawingRail";
import FloatingTicket from "@/components/FloatingTicket";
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
  const [tool, setTool] = useState<Tool>("cursor");
  const [drawings, setDrawings] = useState<Drawing[]>([]);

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

  function pickTool(next: Tool) {
    if (next === "trash") {
      setDrawings([]);
      return;
    }
    setTool(next);
  }

  if (!ready) {
    return <div className="center-screen faint">loading the terminal…</div>;
  }

  const money = (v: number | null | undefined) =>
    `$${(v ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

  const topbar = (
    <>
      <select style={{ width: 180 }} value={accountId ?? ""}
              onChange={(e) => pickAccount(Number(e.target.value))}>
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>{a.label} — {a.venue}</option>
        ))}
      </select>

      {account && (
        <>
          {/* §44.9: the environment is prominent, never buried */}
          <span className={`badge env-${account.environment}`}>
            {account.environment.toUpperCase()}
          </span>

          <span className="spacer" />

          <div className="stat-block">
            <span className="stat">
              <span className="k">balance</span>
              <span className="v">{money(account.balance)}</span>
            </span>
            <span className="stat">
              <span className="k">equity</span>
              <span className="v">{money(account.equity)}</span>
            </span>
            <span className="stat">
              <span className="k">open positions</span>
              <span className="v">{account.open_positions}</span>
            </span>
          </div>

          {!account.attestations?.api_enabled && (
            <span className="badge" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}>
              read-only — attest to trade
            </span>
          )}
        </>
      )}
      <span className="spacer" />
      <LayoutManager layout={layout} onUpdate={(patch: Partial<TerminalLayout>) => updateLayout(patch)} />
    </>
  );

  return (
    <AppShell nav="terminal" topbar={topbar}>
      <div className="terminal-workspace">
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

        {/* the chart workspace: drawing rail + chart + the floating ticket */}
        <section className="panel" style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ display: "flex", flex: 1, minHeight: 0 }}>
            <DrawingRail tool={tool} onTool={pickTool} />
            <div className="chart-area">
              <div className="chart-fill">
                <ChartCanvas
                  bars={bars}
                  symbol={symbol}
                  timeframe={layout.timeframe}
                  onTimeframe={(tf) => updateLayout({ timeframe: tf })}
                  drawTool={tool === "cursor" ? null : tool}
                  drawings={drawings}
                  onAddDrawing={(d) => setDrawings((all) => [...all, d])}
                />
              </div>
              {accountId && (
                <FloatingTicket accountId={accountId} symbol={symbol}
                               onPlaced={() => setRefreshKey((k) => k + 1)} />
              )}
            </div>
          </div>
          <footer className="faint" style={{ padding: "4px 10px", borderTop: "1px solid var(--border)", fontSize: 11 }}>
            {bars.length} {layout.timeframe} bars · source: {barsSource || "—"} ·{" "}
            {drawings.length} drawing{drawings.length === 1 ? "" : "s"} (they ride into an idea's snapshot, §37.3)
          </footer>
        </section>

        {/* the right column: the full ticket + the kill switch (§26.1) */}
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
            <header>Layout</header>
            <div className="panel-body faint" style={{ fontSize: 12 }}>
              The bottom strip carries positions, orders, journal and
              alerts (§35.4); the layout manager keeps your arrangement
              across sessions.
            </div>
          </div>
        </section>
      </div>

      {/* the bottom strip (the references' positions panel): tabs on the
          left, the record's own stats on the right */}
      <section className="panel bottom-panel" style={{ margin: "8px 8px 8px 0" }}>
        <header>
          <div className="tabs">
            {(["positions", "orders", "journal", "alerts"] as const).map((tab) => (
              <button key={tab} className={layout.rightTab === tab ? "active" : ""}
                      onClick={() => updateLayout({ rightTab: tab })}>{tab}</button>
            ))}
          </div>
          <span className="spacer" />
          {account && (
            <div className="stat-block">
              <span className="stat">
                <span className="k">balance</span>
                <span className="v">{money(account.balance)}</span>
              </span>
              <span className="stat">
                <span className="k">equity</span>
                <span className="v">{money(account.equity)}</span>
              </span>
              <span className="stat">
                <span className="k">open</span>
                <span className="v">{account.open_positions}</span>
              </span>
            </div>
          )}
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
      </section>
      </div>
    </AppShell>
  );
}
