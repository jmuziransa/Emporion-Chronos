"use client";

/**
 * The trade screen (Plan §35, after the TradeLocker references — their
 * /trade layout): the left rail carries the app; the top strip is the
 * account's analytics; the chart owns the middle with its drawing rail
 * and the floating one-click ticket; the right column is the watchlist
 * over the order entry and the kill switch; the bottom strip carries
 * the reference's tabs — Positions, Pending, Closed Positions, Order
 * History, Balance, Trades, Alerts — with the stats block and Close
 * All (§26.1's flatten, one deliberate tap).
 *
 * The screen reads state; it never guesses it (§35.4): bars, quotes,
 * positions, orders, journal, alerts and the feeds' status all come
 * from the platform's honest sources, with their confidence words
 * visible. Settings (the rail's gear) shape the chart: trades on
 * chart, the ask line, the countdown, the scale.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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
import { useSettings } from "@/lib/settings";

const BOTTOM_TABS = ["positions", "pending", "closed", "history", "balance",
                     "trades", "alerts"] as const;
type BottomTab = (typeof BOTTOM_TABS)[number];

const TAB_LABELS: Record<BottomTab, string> = {
  positions: "Positions", pending: "Pending", closed: "Closed Positions",
  history: "Order History", balance: "Balance", trades: "Trades",
  alerts: "Alerts",
};

/** the layout manager's persisted id for each tab (the old terminal's
 * "journal" is the trades tab; "orders" is pending) */
const TAB_IDS: Record<BottomTab, TerminalLayout["rightTab"]> = {
  positions: "positions", pending: "orders", closed: "closed",
  history: "history", balance: "balance", trades: "journal", alerts: "alerts",
};
const TAB_BY_ID: Record<string, BottomTab> =
  Object.fromEntries(Object.entries(TAB_IDS).map(([t, id]) => [id, t as BottomTab]));

export default function TradePage() {
  const router = useRouter();
  const [layout, updateLayout] = useLayout();
  const settings = useSettings();
  const [accounts, setAccounts] = useState<any[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [symbol, setSymbol] = useState("EURUSD");
  const [bars, setBars] = useState<ChartBar[]>([]);
  const [barsSource, setBarsSource] = useState("");
  const [barsLimit, setBarsLimit] = useState(400);
  const [quote, setQuote] = useState<{ bid: number | null; ask: number | null } | null>(null);
  const [positions, setPositions] = useState<any[]>([]);
  const [pending, setPending] = useState<any[]>([]);
  const [feeds, setFeeds] = useState<any[]>([]);
  const [refreshKey, setRefreshKey] = useState(0);
  const [ready, setReady] = useState(false);
  const [tool, setTool] = useState<Tool>("cursor");
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [undone, setUndone] = useState<Drawing[]>([]);
  const [chartType, setChartType] = useState<"candles" | "line">("candles");
  const [overlay, setOverlay] = useState<"none" | "sma9">("none");

  const exportCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const chartSectionRef = useRef<HTMLElement | null>(null);

  const account = accounts.find((a) => a.id === accountId) ?? null;
  const tab = TAB_BY_ID[layout.rightTab] ?? "positions";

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
        `/api/market/bars?symbol=${symbol}&timeframe=${layout.timeframe}&limit=${barsLimit}`);
      setBars(body.bars);
      setBarsSource(body.source);
    } catch {
      setBars([]);
    }
  }, [symbol, layout.timeframe, barsLimit]);

  // the live quote for the traded symbol (the floating ticket's prices
  // and the chart's ask line)
  const loadQuote = useCallback(async () => {
    try {
      const rows = await api.get(
        `/api/market/quotes?symbols=${encodeURIComponent(symbol)}`);
      const q = rows.find((r: any) => r.symbol === symbol);
      if (q && !q.stale) setQuote({ bid: q.bid, ask: q.ask });
      else setQuote(null);
    } catch {
      setQuote(null);
    }
  }, [symbol]);

  // the panels' state (§35.4): positions and working orders, re-read on
  // every refresh key change (a fill bumps it)
  const loadPanels = useCallback(async () => {
    if (!accountId) return;
    try {
      const [p, o] = await Promise.all([
        api.get(`/api/accounts/${accountId}/positions`),
        api.get(`/api/accounts/${accountId}/orders`),
      ]);
      setPositions(p);
      setPending(Array.isArray(o) ? o.filter((r: any) => r.status === "working") : []);
    } catch { /* the next poll brings it back */ }
  }, [accountId]);

  // the feeds' own account of themselves (§50): which sources stream
  const loadFeeds = useCallback(async () => {
    try {
      setFeeds(await api.get("/api/market/feeds"));
    } catch {
      setFeeds([]);
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    loadBars();
    loadQuote();
    loadPanels();
    loadFeeds();
    const t = setInterval(() => { loadBars(); loadQuote(); }, 5000);
    const p = setInterval(loadPanels, 5000);
    const f = setInterval(loadFeeds, 15000);
    return () => { clearInterval(t); clearInterval(p); clearInterval(f); };
  }, [ready, loadBars, loadQuote, loadPanels, loadFeeds]);

  useEffect(() => { loadPanels(); }, [refreshKey, loadPanels]);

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

  function addDrawing(d: Drawing) {
    setDrawings((all) => [...all, d]);
    setUndone([]);
  }
  function undo() {
    setDrawings((all) => {
      if (!all.length) return all;
      setUndone((u) => [...u, all[all.length - 1]]);
      return all.slice(0, -1);
    });
  }
  function redo() {
    setUndone((u) => {
      if (!u.length) return u;
      setDrawings((all) => [...all, u[u.length - 1]]);
      return u.slice(0, -1);
    });
  }

  function snapshot() {
    const canvas = exportCanvasRef.current;
    if (!canvas) return;
    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = `${symbol}-${layout.timeframe}-${Date.now()}.png`;
    a.click();
  }

  function fullscreen() {
    const el = chartSectionRef.current;
    if (!el) return;
    if (document.fullscreenElement) document.exitFullscreen();
    else el.requestFullscreen().catch(() => {});
  }

  async function closeAll() {
    if (!accountId) return;
    if (!window.confirm("Close every open position NOW (§26.1's flatten)?")) return;
    await api.post("/api/kill", {
      level: "account", scope: accountId, stop_intents: false, flatten: true,
      reason: "Close All from the trade screen",
    }).catch(() => {});
    setRefreshKey((k) => k + 1);
  }

  const money = (v: number | null | undefined) =>
    `$${(v ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

  const feedBadge = useMemo(() => {
    if (!feeds.length) return null;
    const live = feeds.find((f: any) => f.state === "live");
    const kind = live?.kind ?? feeds[0].kind;
    const state = live?.state ?? feeds[0].state;
    const label = kind === "demo" ? "demo ring" : kind === "mt5-bridge" ? "MT5 bridge"
      : kind === "ws" ? "venue ws" : kind;
    return { label, state, note: live?.note ?? feeds[0].note };
  }, [feeds]);

  if (!ready) {
    return <div className="center-screen faint">loading the terminal…</div>;
  }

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
          <span className={`badge env-${account.environment}`}>
            {account.environment.toUpperCase()}
          </span>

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
              <span className="v">{positions.length || account.open_positions}</span>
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

      {feedBadge && (
        <span className="badge" title={feedBadge.note}
              style={{ cursor: "help" }}>
          feed: {feedBadge.label} · {feedBadge.state}
        </span>
      )}
      <LayoutManager layout={layout} onUpdate={(patch: Partial<TerminalLayout>) => updateLayout(patch)} />
    </>
  );

  return (
    <AppShell nav="trade" topbar={topbar}>
      <div className="trade-workspace">
        <div className="trade-main">
          {/* the chart section: its toolbar, the drawing rail, the chart,
              the floating one-click ticket */}
          <section className="panel" ref={chartSectionRef}
                   style={{ display: "flex", flexDirection: "column", minWidth: 0 }}>
            <div className="chart-toolbar">
              <button className={chartType === "candles" ? "active" : ""}
                      title="candlesticks"
                      onClick={() => setChartType("candles")}>▤</button>
              <button className={chartType === "line" ? "active" : ""}
                      title="line chart"
                      onClick={() => setChartType("line")}>〜</button>
              <span className="toolbar-sep" />
              <button className={overlay === "sma9" ? "active" : ""}
                      title="SMA 9 overlay (ƒx indicators)"
                      onClick={() => setOverlay(overlay === "sma9" ? "none" : "sma9")}>ƒx</button>
              <span className="toolbar-sep" />
              <button title="zoom out (fewer bars)" onClick={() => setBarsLimit(200)}>−</button>
              <button title="zoom in (more bars)" onClick={() => setBarsLimit(800)}>+</button>
              <span className="toolbar-sep" />
              <button title="screenshot the chart" onClick={snapshot}>📷</button>
              <button title="fullscreen" onClick={fullscreen}>⛶</button>
              <span className="spacer" />
              <span className="faint" style={{ fontSize: 11 }}>
                {symbol} · {bars.length} bars · source: {barsSource || "—"}
              </span>
            </div>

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
                    onAddDrawing={addDrawing}
                    onUndo={undo}
                    onRedo={redo}
                    settings={settings.chart}
                    positions={settings.platform.tradesOnChart ? positions : []}
                    askPrice={settings.platform.showAskLine ? (quote?.ask ?? null) : null}
                    chartType={chartType}
                    overlay={overlay}
                    exportCanvasRef={exportCanvasRef}
                  />
                </div>
                {settings.platform.oneClickTrading && accountId && (
                  <FloatingTicket accountId={accountId} symbol={symbol}
                                 onPlaced={() => setRefreshKey((k) => k + 1)} />
                )}
              </div>
            </div>
          </section>

          {/* the right column: the watchlist over the order entry and the
              kill switch (§26.1) */}
          <section style={{ display: "flex", flexDirection: "column", gap: 8,
                           width: 340, flex: "0 0 340px", minHeight: 0 }}>
            <div className="panel" style={{ flex: "1 1 40%", display: "flex",
                                           flexDirection: "column", minHeight: 160 }}>
              <header>Watchlist</header>
              <div className="panel-body" style={{ overflow: "auto" }}>
                <Watchlist selected={symbol} onSelect={setSymbol} />
              </div>
            </div>

            <div className="panel" style={{ flex: "0 0 auto" }}>
              <header>Order entry</header>
              <div className="panel-body">
                {account?.environment === "live" && !account.live_permitted && (
                  <div className="error" style={{ fontSize: 11, marginBottom: 8 }}>
                    live orders are locked on this account —{" "}
                    <a href="/kill">earn live authorization</a> (checklist, code,
                    cooling delay)
                  </div>
                )}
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
          </section>
        </div>

        {/* the bottom strip (the references' positions panel): the
            reference's tabs, the stats block, Close All */}
        <section className="panel bottom-panel">
          <header>
            <div className="tabs">
              {BOTTOM_TABS.map((t) => (
                <button key={t} className={tab === t ? "active" : ""}
                        onClick={() => updateLayout({ rightTab: TAB_IDS[t] })}>
                  {TAB_LABELS[t]}
                  {t === "positions" && !!positions.length ? ` ${positions.length}` : ""}
                  {t === "pending" && !!pending.length ? ` ${pending.length}` : ""}
                </button>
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
                  <span className="v">{positions.length || account.open_positions}</span>
                </span>
              </div>
            )}
            <button className="danger" onClick={closeAll}
                    title="§26.1's flatten, one deliberate tap">Close All ▾</button>
          </header>
          <div className="panel-body">
            {tab === "positions" && accountId && (
              <PositionsPanel accountId={accountId} refreshKey={refreshKey} />
            )}
            {tab === "pending" && accountId && (
              <OrdersPanel accountId={accountId} refreshKey={refreshKey} />
            )}
            {tab === "closed" && accountId && (
              <ClosedPositions accountId={accountId} refreshKey={refreshKey} />
            )}
            {tab === "history" && accountId && (
              <OrderHistory accountId={accountId} refreshKey={refreshKey} />
            )}
            {tab === "balance" && account && <BalanceCard account={account} />}
            {tab === "trades" && accountId && <JournalPanel accountId={accountId} />}
            {tab === "alerts" && <AlertFeed />}
          </div>
        </section>
      </div>
    </AppShell>
  );
}

/** Closed Positions — the journal's rows with a realized P&L. */
function ClosedPositions({ accountId, refreshKey }: {
  accountId: number; refreshKey: number;
}) {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => {
    api.get(`/api/journal?account_id=${accountId}`).then((all: any[]) => {
      setRows((all ?? []).filter((e) => e.pnl !== null && e.pnl !== undefined));
    }).catch(() => {});
  }, [accountId, refreshKey]);
  if (!rows.length)
    return <div className="empty">no closed positions in the journal yet</div>;
  return (
    <table className="grid">
      <thead>
        <tr><th>Closed</th><th>Instrument</th><th>Side</th><th>Qty</th>
            <th>Entry</th><th>Exit</th><th>P&L</th><th>R</th><th>Src</th></tr>
      </thead>
      <tbody>
        {rows.map((e) => (
          <tr key={e.id}>
            <td className="faint">{new Date(e.ts).toLocaleString()}</td>
            <td>{e.instrument}</td>
            <td className={e.side === "buy" ? "up" : "down"}>{e.side}</td>
            <td>{e.qty?.toFixed(2)}</td>
            <td>{e.entry_price?.toFixed(5)}</td>
            <td>{e.exit_price?.toFixed(5) ?? "—"}</td>
            <td className={e.pnl >= 0 ? "up" : "down"}>
              ${e.pnl.toFixed(2)}
            </td>
            <td className="faint">{e.r_multiple?.toFixed(2) ?? "—"}</td>
            <td className="faint">{e.source}{e.replay ? " (replay)" : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Order History — the venue's fills, the record's own words. */
function OrderHistory({ accountId, refreshKey }: {
  accountId: number; refreshKey: number;
}) {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => {
    api.get(`/api/accounts/${accountId}/fills`).then(setRows).catch(() => {});
  }, [accountId, refreshKey]);
  if (!rows.length) return <div className="empty">no fills yet</div>;
  return (
    <table className="grid">
      <thead>
        <tr><th>Filled</th><th>Order</th><th>Qty</th><th>Price</th><th>Fee</th><th>Venue fill</th></tr>
      </thead>
      <tbody>
        {rows.map((f) => (
          <tr key={f.id}>
            <td className="faint">
              {new Date(f.filled_at).toLocaleString()}
            </td>
            <td>#{f.order_id}</td>
            <td>{f.qty}</td>
            <td className="mono">{f.price?.toFixed(5)}</td>
            <td className="faint">{f.fee ? `$${f.fee}` : "—"}</td>
            <td className="faint">{f.venue_fill_id ?? "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Balance — the account's own words: the environment, the rails, the
 * attestations (§44.9: prominent, never buried). */
function BalanceCard({ account }: { account: any }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10 }}>
      <table className="grid">
        <tbody>
          <tr><td className="faint">balance</td><td className="mono">${account.balance?.toFixed(2)}</td></tr>
          <tr><td className="faint">equity</td><td className="mono">${account.equity?.toFixed(2)}</td></tr>
          <tr><td className="faint">currency</td><td className="mono">{account.currency}</td></tr>
          <tr><td className="faint">environment</td>
              <td><span className={`badge env-${account.environment}`}>
                {account.environment.toUpperCase()}
              </span></td></tr>
        </tbody>
      </table>
      <table className="grid">
        <tbody>
          <tr><td className="faint">venue</td><td>{account.venue_name} ({account.venue})</td></tr>
          <tr><td className="faint">login</td><td className="mono">{account.login ?? "—"}</td></tr>
          <tr><td className="faint">rails</td><td className="mono">{(account.rails ?? []).join(", ") || "—"}</td></tr>
          <tr><td className="faint">attestations</td>
              <td>
                <span className="badge">{account.attestations?.api_enabled ? "api" : "no api"}</span>{" "}
                <span className="badge">{account.attestations?.bots_allowed ? "bots" : "no bots"}</span>{" "}
                <span className="badge">{account.attestations?.copying_allowed ? "copy" : "no copy"}</span>
              </td></tr>
        </tbody>
      </table>
    </div>
  );
}
