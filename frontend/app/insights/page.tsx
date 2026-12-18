"use client";

/**
 * Insights (after the TradeLocker reference's Insights page) — the
 * account's closed trades, distilled: the six reference metrics, the
 * cumulative P&L curve, the per-day calendar, the journal, the habits
 * and the instrument analytics.
 *
 * Everything comes from the record through the insights engine
 * (§37/§53): plain arithmetic over the journal's own rows, with the
 * sample-size note shown until the averages mean anything. Nothing is
 * extrapolated and nothing is advice — an average is not a prediction.
 */

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import AppShell from "@/components/AppShell";
import { api } from "@/lib/api";

type Tab = "overview" | "journal" | "habits" | "analytics";
const DAYS_OPTIONS = [30, 90, 365];

export default function InsightsPage() {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("overview");
  const [accounts, setAccounts] = useState<any[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [days, setDays] = useState(90);
  const [instrument, setInstrument] = useState("all");
  const [payload, setPayload] = useState<any>(null);
  const [journal, setJournal] = useState<any[]>([]);

  useEffect(() => {
    api.get("/api/accounts").then((rows) => {
      if (!rows.length) {
        router.push("/onboarding");
        return;
      }
      const saved = Number(window.localStorage.getItem("emporion.account"));
      setAccountId(rows.some((a: any) => a.id === saved) ? saved : rows[0].id);
      setAccounts(rows);
    }).catch(() => {});
  }, [router]);

  useEffect(() => {
    if (!accountId) return;
    api.get(`/api/analysis/insights/${accountId}?days=${days}&instrument=${instrument}`)
      .then(setPayload).catch(() => setPayload(null));
  }, [accountId, days, instrument]);

  useEffect(() => {
    if (!accountId || tab !== "journal") return;
    api.get(`/api/journal?account_id=${accountId}`).then(setJournal).catch(() => {});
  }, [accountId, tab, payload]);

  const account = accounts.find((a) => a.id === accountId) ?? null;
  const closedRows = useMemo(
    () => (journal ?? []).filter((e: any) => e.pnl !== null && e.pnl !== undefined),
    [journal]);

  // the instrument filter's options: the journal's own instruments
  const instruments = useMemo(
    () => Array.from(new Set(closedRows.map((e: any) => e.instrument))).sort(),
    [closedRows]);

  // the Analytics tab's tables: plain math on the same rows
  const byInstrument = useMemo(() => {
    const m = new Map<string, { trades: number; pnl: number; wins: number }>();
    for (const e of closedRows) {
      const r = m.get(e.instrument) ?? { trades: 0, pnl: 0, wins: 0 };
      r.trades += 1;
      r.pnl += e.pnl;
      if (e.pnl > 0) r.wins += 1;
      m.set(e.instrument, r);
    }
    return [...m.entries()].sort((a, b) => b[1].pnl - a[1].pnl);
  }, [closedRows]);

  const byHour = useMemo(() => {
    const m = new Map<number, { trades: number; pnl: number }>();
    for (const e of closedRows) {
      const h = new Date(e.ts).getHours();
      const r = m.get(h) ?? { trades: 0, pnl: 0 };
      r.trades += 1;
      r.pnl += e.pnl;
      m.set(h, r);
    }
    return [...m.entries()].sort((a, b) => a[0] - b[0]);
  }, [closedRows]);

  if (!accountId || !account) {
    return <div className="center-screen faint">loading insights…</div>;
  }

  const s = payload?.stats ?? {};
  const money = (v: any) =>
    v === null || v === undefined ? "—" :
      `$${Number(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

  const topbar = (
    <>
      <strong>Insights</strong>
      <span className={`badge env-${account.environment}`}>
        {account.environment.toUpperCase()}
      </span>
      <span className="dim">{account.label}</span>
      <span className="faint mono" style={{ fontSize: 11 }}>#{account.id}</span>
      <span className="spacer" />
      <select value={instrument} onChange={(e) => setInstrument(e.target.value)}
              title="instruments">
        <option value="all">All instruments</option>
        {instruments.map((sym) => <option key={sym} value={sym}>{sym}</option>)}
      </select>
      <select value={days} onChange={(e) => setDays(Number(e.target.value))}
              title="the window">
        {DAYS_OPTIONS.map((d) => (
          <option key={d} value={d}>Last {d} days</option>
        ))}
      </select>
    </>
  );

  return (
    <AppShell nav="insights" topbar={topbar}>
      <div className="tabs" style={{ padding: "0 12px", borderBottom: "1px solid var(--border)" }}>
        {(["overview", "journal", "habits", "analytics"] as const).map((t) => (
          <button key={t} className={tab === t ? "active" : ""}
                  onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>

      {payload?.sample_note && tab !== "journal" && (
        <div className="sample-banner">ⓘ {payload.sample_note}</div>
      )}

      {tab === "overview" && payload && (
        <>
          <div className="stat-cards">
            <StatCard k="Net P&L ⓘ" v={money(s.net_pnl)}
                      caption={`${payload.counts.closed_trades} closed trades in the window`}
                      good={s.net_pnl >= 0} />
            <StatCard k="Expectancy ⓘ"
                      v={money(s.expectancy)}
                      caption="(win rate × average win) − (loss rate × average loss)"
                      good={s.expectancy >= 0} />
            <StatCard k="Profit factor ⓘ" v={String(s.profit_factor ?? "—")}
                      caption="gross profit ÷ gross loss · break-even 1.00"
                      good={Number(s.profit_factor) >= 1} />
            <StatCard k="Trade win % ⓘ" v={`${s.win_pct ?? 0}%`}
                      caption={`${payload.counts.wins} wins · ${payload.counts.losses} losses`}
                      good={(s.win_pct ?? 0) >= 50} />
            <StatCard k="Max drawdown ⓘ" v={money(s.max_drawdown)}
                      caption="peak-to-trough on the cumulative curve"
                      good={false} />
            <StatCard k="Recovery factor ⓘ" v={String(s.recovery_factor ?? "—")}
                      caption="net P&L ÷ max drawdown · break-even 1.00"
                      good={Number(s.recovery_factor) >= 1} />
          </div>

          <div className="insights-body">
            <div className="panel">
              <header>P&L curve ⓘ — cumulative net P&L · {payload.counts.closed_trades} closed trades</header>
              <div className="panel-body">
                <PnlCurve curve={payload.curve ?? []} />
              </div>
            </div>

            <div className="panel" style={{ flex: "1 1 300px" }}>
              <header>Calendar</header>
              <div className="panel-body">
                <Calendar days={payload.calendar ?? { days: [] }} />
              </div>
            </div>
          </div>
        </>
      )}

      {tab === "journal" && (
        <div style={{ padding: 12 }}>
          {!closedRows.length ? (
            <div className="empty">the journal feeds live from fills (§17.1) — no closed trades yet</div>
          ) : (
            <table className="grid">
              <thead>
                <tr><th>Closed</th><th>Instrument</th><th>Side</th><th>Qty</th>
                    <th>Entry</th><th>Exit</th><th>P&L</th><th>R</th><th>Strategy</th><th>Src</th></tr>
              </thead>
              <tbody>
                {closedRows.map((e: any) => (
                  <tr key={e.id}>
                    <td className="faint">{new Date(e.ts).toLocaleString()}</td>
                    <td>{e.instrument}</td>
                    <td className={e.side === "buy" ? "up" : "down"}>{e.side}</td>
                    <td>{e.qty?.toFixed(2)}</td>
                    <td>{e.entry_price?.toFixed(5)}</td>
                    <td>{e.exit_price?.toFixed(5) ?? "—"}</td>
                    <td className={e.pnl >= 0 ? "up" : "down"}>${e.pnl.toFixed(2)}</td>
                    <td className="faint">{e.r_multiple?.toFixed(2) ?? "—"}</td>
                    <td className="faint">{e.strategy_ref ?? "—"}</td>
                    <td className="faint">{e.source}{e.replay ? " (replay)" : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "habits" && payload && (
        <div style={{ padding: 12, maxWidth: 720 }}>
          <div className="dim" style={{ marginBottom: 10 }}>
            Habits read every trade the account closes, in plain math —
            not AI. Each needs enough trades behind it to be worth saying.
          </div>
          {payload.habits?.note && <div className="sample-banner">ⓘ {payload.habits.note}</div>}
          {(payload.habits?.items ?? []).map((h: any) => (
            <div key={h.habit} className="habit-card">
              <div>
                <strong>{h.habit}</strong>
                <div className="faint" style={{ fontSize: 12 }}>{h.detail}</div>
              </div>
              <div className="mono" style={{ color: h.cost <= 0 ? "var(--down)" : "var(--up)" }}>
                {money(h.cost)}
              </div>
            </div>
          ))}
          {!payload.habits?.note && !(payload.habits?.items ?? []).length && (
            <div className="empty">no habits with enough trades behind them</div>
          )}
        </div>
      )}

      {tab === "analytics" && (
        <div style={{ padding: 12, display: "flex", gap: 12, flexWrap: "wrap" }}>
          <table className="grid" style={{ flex: "1 1 320px" }}>
            <thead>
              <tr><th>Instrument</th><th>Trades</th><th>Win rate</th><th>Net P&L</th></tr>
            </thead>
            <tbody>
              {byInstrument.map(([sym, r]) => (
                <tr key={sym}>
                  <td>{sym}</td>
                  <td>{r.trades}</td>
                  <td>{Math.round((100 * r.wins) / r.trades)}%</td>
                  <td className={r.pnl >= 0 ? "up" : "down"}>${r.pnl.toFixed(2)}</td>
                </tr>
              ))}
              {!byInstrument.length && <tr><td className="empty" colSpan={4}>no closed trades yet</td></tr>}
            </tbody>
          </table>
          <table className="grid" style={{ flex: "1 1 260px" }}>
            <thead>
              <tr><th>Hour (local)</th><th>Trades</th><th>Net P&L</th></tr>
            </thead>
            <tbody>
              {byHour.map(([h, r]) => (
                <tr key={h}>
                  <td>{String(h).padStart(2, "0")}:00</td>
                  <td>{r.trades}</td>
                  <td className={r.pnl >= 0 ? "up" : "down"}>${r.pnl.toFixed(2)}</td>
                </tr>
              ))}
              {!byHour.length && <tr><td className="empty" colSpan={3}>no closed trades yet</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </AppShell>
  );
}

function StatCard({ k, v, caption, good }: {
  k: string; v: string; caption: string; good: boolean;
}) {
  return (
    <div className="stat-card">
      <div className="k">{k}</div>
      <div className={`v ${good === null ? "" : good ? "up" : "down"}`}>{v}</div>
      <div className="c">{caption}</div>
    </div>
  );
}

function PnlCurve({ curve }: { curve: { ts: string; cum: number }[] }) {
  if (!curve?.length) return <div className="empty">no closed trades in the window</div>;
  const w = 640, h = 180;
  const values = curve.map((p) => p.cum);
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  const span = hi - lo || 1;
  const pts = curve.map((p, i) => {
    const x = (i / Math.max(1, curve.length - 1)) * w;
    const y = h - ((p.cum - lo) / span) * (h - 12) - 6;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  const zeroY = h - ((0 - lo) / span) * (h - 12) - 6;
  const up = values[values.length - 1] >= 0;
  const color = up ? "#26a69a" : "#ef5350";
  return (
    <svg viewBox={`0 0 ${w} ${h}`}
         style={{ width: "100%", height: 180, background: "var(--bg-panel-2)", borderRadius: 8 }}>
      <line x1="0" y1={zeroY} x2={w} y2={zeroY} stroke="#232833" strokeDasharray="4 4" />
      <polyline fill="none" stroke={color} strokeWidth="1.8" points={pts} />
      {lo < 0 && (
        <polygon fill={color} fillOpacity="0.08"
                 points={`0,${zeroY} ${pts} ${w},${zeroY}`} />
      )}
    </svg>
  );
}

function Calendar({ days }: {
  days: { days: { date: string; pnl: number; trades: number }[];
          green_days?: number; red_days?: number;
          best_day?: any; worst_day?: any };
}) {
  const rows = days.days ?? [];
  if (!rows.length) return <div className="empty">no closed trades yet</div>;
  const first = new Date(rows[0].date);
  const last = new Date(rows[rows.length - 1].date);
  // a month grid around the last month with activity
  const month = new Date(Date.UTC(last.getUTCFullYear(), last.getUTCMonth(), 1));
  const startPad = (month.getUTCDay() + 6) % 7;   // Monday-first
  const dim = new Date(Date.UTC(last.getUTCFullYear(), last.getUTCMonth() + 1, 0)).getUTCDate();
  const byDate = new Map(rows.map((d) => [d.date, d]));
  const fmt = (d: Date) => d.toISOString().slice(0, 10);
  const cells: any[] = [];
  for (let i = 0; i < startPad; i++) cells.push(null);
  for (let day = 1; day <= dim; day++) {
    const d = new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth(), day));
    cells.push(byDate.get(fmt(d)) ?? { date: fmt(d), pnl: null, trades: 0 });
  }
  const title = month.toLocaleDateString([], { month: "long", year: "numeric" });
  return (
    <div>
      <div className="dim" style={{ marginBottom: 6 }}>
        {title} — {first.getUTCDate()} {first.toLocaleDateString([], { month: "short" })} to{" "}
        {last.getUTCDate()} {last.toLocaleDateString([], { month: "short" })}
      </div>
      <div className="cal-grid">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => (
          <div key={d} className="cal-head">{d}</div>
        ))}
        {cells.map((c, i) => (
          <div key={i} className={`cal-day ${!c ? "" : c.pnl === null ? "" : c.pnl > 0 ? "win" : "loss"}`}>
            {c && (
              <>
                <span className="d">{Number(c.date.slice(8))}</span>
                <div className="mono" style={{
                  color: c.pnl > 0 ? "var(--up)" : c.pnl < 0 ? "var(--down)" : "var(--text-faint)",
                  fontSize: 11,
                }}>
                  {c.pnl === null ? "" : `${c.pnl >= 0 ? "+" : ""}$${c.pnl.toFixed(0)}`}
                </div>
                <div className="faint" style={{ fontSize: 10 }}>{c.trades || ""}</div>
              </>
            )}
          </div>
        ))}
      </div>
      <div className="faint" style={{ marginTop: 8, fontSize: 11, display: "flex", gap: 12 }}>
        <span>green days {days.green_days ?? 0}</span>
        <span>red days {days.red_days ?? 0}</span>
        {days.worst_day && <span>worst day ${days.worst_day.pnl.toFixed(0)}</span>}
      </div>
    </div>
  );
}
