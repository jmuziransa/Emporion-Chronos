"use client";

/**
 * The replay terminal (Plan §54.1, §36.7) — practice against history.
 *
 * The hide-forward rule is enforced SERVER-side (the engine never sends a
 * bar beyond the cursor), the fills are simulated by the same cost model
 * the backtester pays, and every journal entry lands replay-flagged —
 * practice that never pretends to be performance.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import ChartCanvas, { Bar } from "@/components/ChartCanvas";
import { api, ApiError } from "@/lib/api";

const TIMEFRAMES = ["M1", "M5", "M15", "H1", "H4", "D1"];

export default function ReplayPage() {
  const [instruments, setInstruments] = useState<string[]>([]);
  const [symbol, setSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("M1");
  const [session, setSession] = useState<any>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [cursor, setCursor] = useState(0);
  const [total, setTotal] = useState(0);
  const [state, setState] = useState("paused");
  const [speed, setSpeed] = useState(2);
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [qty, setQty] = useState("0.10");
  const [type, setType] = useState("market");
  const [limitPrice, setLimitPrice] = useState("");
  const [journal, setJournal] = useState<any[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    api.get("/api/market/instruments").then((rows) => {
      setInstruments(rows.map((r: any) => r.symbol));
      if (rows.length && !rows.some((r: any) => r.symbol === symbol)) {
        setSymbol(rows[0].symbol);
      }
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const refresh = useCallback(async (id: number) => {
    const view = await api.get(`/api/replay/sessions/${id}/bars?limit=500`);
    setBars(view.bars);
    setCursor(view.cursor);
    setTotal(view.total);
    setState(view.state);
  }, []);

  async function create() {
    setBusy(true);
    setNotice(null);
    try {
      const s = await api.post("/api/replay/sessions", { symbol, timeframe });
      setSession(s);
      setBars([]);
      await refresh(s.session_id);
      setJournal([]);
    } catch (err) {
      setNotice(err instanceof ApiError ? String(err.message) : "could not start the session");
    } finally {
      setBusy(false);
    }
  }

  async function step(n: number) {
    if (!session) return;
    const out = await api.post(`/api/replay/sessions/${session.session_id}/step`, { n });
    await refresh(session.session_id);
    if (out.fills?.length) {
      setNotice(`filled: ${out.fills.map((f: any) => `${f.qty} @ ${f.price.toFixed(5)} (${f.truth_label})`).join(", ")}`);
    }
  }

  function play() {
    if (!session) return;
    api.post(`/api/replay/sessions/${session.session_id}/play`, { speed });
    setState("playing");
    if (timer.current) clearInterval(timer.current);
    timer.current = setInterval(() => {
      step(1).catch(() => {});
    }, Math.max(80, 1000 / speed));
  }

  function pause() {
    if (!session) return;
    api.post(`/api/replay/sessions/${session.session_id}/pause`);
    setState("paused");
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
  }

  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  async function place(e: React.FormEvent) {
    e.preventDefault();
    if (!session) return;
    setNotice(null);
    try {
      const body: any = { side, type, quantity: parseFloat(qty) };
      if (type === "limit" && limitPrice) body.limit_price = parseFloat(limitPrice);
      const out = await api.post(`/api/replay/sessions/${session.session_id}/orders`, body);
      setNotice(out.ok ? "resting until the next bar — the anti-lookahead rule"
                      : `rejected [${out.rail}]: ${out.reason}`);
    } catch (err: any) {
      setNotice(err instanceof ApiError ? (err.rejection?.reason ?? err.message) : String(err));
    }
  }

  async function loadJournal() {
    if (!session) return;
    const rows = await api.get(`/api/replay/sessions/${session.session_id}/journal`);
    setJournal(rows);
  }

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <span className="dim">replay — practice against history (§54.1)</span>
        <span className="spacer" />
        <a href="/" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>← terminal</a>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 300px", gap: 8, padding: 8, height: "calc(100vh - 44px)" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, minHeight: 0 }}>
          <div className="panel" style={{ flex: "0 0 auto", padding: 8, display: "flex", gap: 8, alignItems: "center" }}>
            <select style={{ width: 130 }} value={symbol}
                    onChange={(e) => setSymbol(e.target.value)} disabled={!!session}>
              {instruments.map((s) => <option key={s}>{s}</option>)}
            </select>
            <select style={{ width: 80 }} value={timeframe}
                    onChange={(e) => setTimeframe(e.target.value)} disabled={!!session}>
              {TIMEFRAMES.map((tf) => <option key={tf}>{tf}</option>)}
            </select>
            <button className="primary" onClick={create} disabled={busy || !!session}>
              {session ? "session live" : "start session"}
            </button>
            <span className="spacer" />
            <button disabled={!session} onClick={() => step(1)}>step ▸</button>
            <button disabled={!session} onClick={() => step(10)}>+10</button>
            {state === "playing"
              ? <button onClick={pause}>⏸ pause</button>
              : <button disabled={!session} onClick={play}>▶ play</button>}
            <select style={{ width: 70 }} value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
              {[1, 2, 4, 8].map((s) => <option key={s} value={s}>{s}x</option>)}
            </select>
          </div>

          <div className="panel" style={{ flex: 1, minHeight: 0 }}>
            <div style={{ flex: 1, minHeight: 0 }}>
              <ChartCanvas bars={bars} symbol={symbol} timeframe={timeframe}
                           onTimeframe={() => {}} />
            </div>
            <footer className="faint" style={{ padding: "4px 10px", borderTop: "1px solid var(--border)", fontSize: 11 }}>
              bar {cursor + 1} of {total} — hide-forward is the server's rule; the chart
              cannot look ahead even if it tried
            </footer>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 8, minHeight: 0 }}>
          <div className="panel" style={{ flex: "0 0 auto" }}>
            <header>Replay ticket</header>
            <div className="panel-body">
              <form className="ticket" onSubmit={place}>
                <div className="row">
                  <button type="button" className={`side-buy ${side === "buy" ? "active" : ""}`}
                          style={{ color: side === "buy" ? "#fff" : "var(--up)" }}
                          onClick={() => setSide("buy")}>BUY</button>
                  <button type="button" className={`side-sell ${side === "sell" ? "active" : ""}`}
                          style={{ color: side === "sell" ? "#fff" : "var(--down)" }}
                          onClick={() => setSide("sell")}>SELL</button>
                </div>
                <div className="row">
                  <div className="field">
                    <label>Type</label>
                    <select value={type} onChange={(e) => setType(e.target.value)}>
                      <option value="market">Market</option>
                      <option value="limit">Limit</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Qty (lots)</label>
                    <input value={qty} onChange={(e) => setQty(e.target.value)} />
                  </div>
                </div>
                {type === "limit" && (
                  <div className="row">
                    <div className="field">
                      <label>Limit price</label>
                      <input value={limitPrice} onChange={(e) => setLimitPrice(e.target.value)} />
                    </div>
                  </div>
                )}
                <button className="primary" style={{ width: "100%", padding: 9 }} disabled={!session}>
                  place against history
                </button>
              </form>
              {notice && <div className="verdict filled" style={{ marginTop: 8 }}>{notice}</div>}
              <div className="dim" style={{ marginTop: 8, fontSize: 11 }}>
                fills pay the same cost model as the backtester (§52.2); limits fill
                only on trade-through, never touch.
              </div>
            </div>
          </div>

          <div className="panel" style={{ flex: 1, minHeight: 140 }}>
            <header>
              Practice journal
              <span className="spacer" />
              <button style={{ padding: "2px 8px", fontSize: 11 }} onClick={loadJournal}>
                refresh
              </button>
            </header>
            <div className="panel-body">
              {journal.length === 0 && <div className="empty">replay-flagged entries land here</div>}
              {journal.map((e, i) => (
                <div key={i} className="mono" style={{ padding: "3px 0", fontSize: 12 }}>
                  <span className={e.side === "buy" ? "up" : "down"}>{e.side}</span> {e.qty} {e.instrument}
                  {" "}@ {e.entry_price?.toFixed(5)}
                  <span className="badge" style={{ marginLeft: 8 }}>replay</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
