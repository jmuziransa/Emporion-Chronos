"use client";

/**
 * The ticket (Plan §35.2, §48.1) — one statement of a wanted trade.
 *
 * The risk calculator is the same math the platform runs (§35.2: floored
 * to the lot step, never rounded — 0.6667 raw becomes 0.66 lots risking
 * $99 of a $100 budget): the preview calls the platform, so what the user
 * sees is exactly what the relay would submit. Rejections come back as
 * §48.9's catalog: rail, reason, remedy — never a bare error code.
 */

import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";

type Verdict = { ok: boolean; text: string; remedy?: string };

export default function Ticket({
  accountId,
  symbol,
  pricePrecision = 5,
  onPlaced,
}: {
  accountId: number;
  symbol: string;
  pricePrecision?: number;
  onPlaced?: () => void;
}) {
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [type, setType] = useState("market");
  const [quantity, setQuantity] = useState("0.10");
  const [limitPrice, setLimitPrice] = useState("");
  const [stopPrice, setStopPrice] = useState("");

  // the risk calculator's inputs (defaults from §35.2's worked example)
  const [riskPct, setRiskPct] = useState("1.0");
  const [stopPips, setStopPips] = useState("15");
  const [calc, setCalc] = useState<any>(null);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [busy, setBusy] = useState(false);

  const runCalc = useCallback(async () => {
    try {
      const body = {
        risk_pct: parseFloat(riskPct) || 0,
        stop_pips: parseFloat(stopPips) || 0,
      };
      const out = await api.post(
        `/api/accounts/${accountId}/risk-calculator`, body);
      setCalc(out);
    } catch {
      setCalc(null);
    }
  }, [accountId, riskPct, stopPips]);

  useEffect(() => {
    const t = setTimeout(runCalc, 250);
    return () => clearTimeout(t);
  }, [runCalc]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setVerdict(null);
    try {
      const body: any = {
        instrument: symbol,
        side,
        type,
        quantity: parseFloat(quantity),
        surface: "ticket",
      };
      if (type !== "market" && limitPrice) body.limit_price = parseFloat(limitPrice);
      if ((type === "stop" || type === "stop_limit") && stopPrice)
        body.stop_price = parseFloat(stopPrice);
      const resp = await api.post(`/api/accounts/${accountId}/orders`, body);
      setVerdict({
        ok: true,
        text: `${resp.status} — ${resp.instrument} ${resp.side} ${resp.quantity} @ ${
          resp.fill ? resp.fill.price.toFixed(pricePrecision) : "working"
        }`,
      });
      onPlaced?.();
    } catch (err) {
      if (err instanceof ApiError) {
        const r = err.rejection;
        if (r) {
          setVerdict({ ok: false, text: `[${r.rail}] ${r.reason}`, remedy: r.remedy });
        } else {
          const detail = err.detail?.detail ?? err.detail;
          setVerdict({
            ok: false,
            text: typeof detail === "string" ? detail : JSON.stringify(detail),
          });
        }
      } else {
        setVerdict({ ok: false, text: String(err) });
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="ticket" onSubmit={submit}>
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
            <option value="stop">Stop</option>
          </select>
        </div>
        <div className="field">
          <label>Quantity (lots)</label>
          <input value={quantity} onChange={(e) => setQuantity(e.target.value)}
                 inputMode="decimal" />
        </div>
      </div>

      {type !== "market" && (
        <div className="row">
          {type !== "stop" && (
            <div className="field">
              <label>Limit price</label>
              <input value={limitPrice} onChange={(e) => setLimitPrice(e.target.value)}
                     inputMode="decimal" placeholder="—" />
            </div>
          )}
          <div className="field">
            <label>Stop price</label>
            <input value={stopPrice} onChange={(e) => setStopPrice(e.target.value)}
                   inputMode="decimal" placeholder="—" />
          </div>
        </div>
      )}

      {/* §35.2: the risk calculator — floored sizing, live from the platform */}
      <div className="calc">
        <div className="row" style={{ marginBottom: 6 }}>
          <div className="field">
            <label>Risk %</label>
            <input value={riskPct} onChange={(e) => setRiskPct(e.target.value)}
                   inputMode="decimal" />
          </div>
          <div className="field">
            <label>Stop (pips)</label>
            <input value={stopPips} onChange={(e) => setStopPips(e.target.value)}
                   inputMode="decimal" />
          </div>
        </div>
        {calc ? (
          <>
            <div className="line"><span>risk budget</span><span className="v">${calc.risk_usd.toFixed(0)}</span></div>
            <div className="line"><span>sized</span>
              <span className="v">{calc.lots.toFixed(2)} lots{calc.floored ? ` (from ${calc.raw_lots.toFixed(4)})` : ""}</span></div>
            <div className="line"><span>risk at fill</span><span className="v">${calc.risk_at_fill.toFixed(0)}</span></div>
            <div className="line"><span>notional / margin</span>
              <span className="v">${calc.notional.toLocaleString(undefined, { maximumFractionDigits: 0 })} / ${calc.margin.toFixed(0)}</span></div>
            {calc.floored && (
              <div className="note">floored to the venue step — never rounded up (§35.2)</div>
            )}
            <button type="button" style={{ width: "100%", marginTop: 6 }}
                    onClick={() => setQuantity(calc.lots.toFixed(2))}>
              Use sized quantity
            </button>
          </>
        ) : (
          <div className="empty" style={{ padding: 6 }}>calculator unavailable</div>
        )}
      </div>

      <button className="primary" style={{ width: "100%", padding: 10, fontWeight: 700 }}
              disabled={busy || !parseFloat(quantity)}>
        {side === "buy" ? "Buy" : "Sell"} {symbol}
      </button>

      {verdict && (
        <div className={`verdict ${verdict.ok ? "filled" : "rejected"}`}>
          <span className="rail">{verdict.ok ? "✓ " : "✕ "}</span>
          {verdict.text}
          {verdict.remedy && <div className="remedy">{verdict.remedy}</div>}
        </div>
      )}
    </form>
  );
}
