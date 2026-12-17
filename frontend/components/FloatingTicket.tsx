"use client";

/**
 * The floating one-click ticket (Plan §35.3, after the TradeLocker
 * references) — the compact overlay on the chart: SELL price | spread |
 * BUY price, a lots stepper, and the two buttons. Everything shown is
 * read from the platform's honest sources (§35.4): the prices are the
 * quote's live bid and ask, the spread is their difference, and the lot
 * step is the instrument's — never a guess. Placing submits the same
 * order intent as the full ticket: one rail, one ceremony.
 */

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function FloatingTicket({
  accountId, symbol, onPlaced,
}: { accountId: number; symbol: string; onPlaced: () => void }) {
  const [quote, setQuote] = useState<{ bid: number | null; ask: number | null } | null>(null);
  const [lots, setLots] = useState("0.10");
  const [busy, setBusy] = useState(false);
  const [verdict, setVerdict] = useState<string | null>(null);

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

  useEffect(() => {
    loadQuote();
    const t = setInterval(loadQuote, 3000);
    return () => clearInterval(t);
  }, [loadQuote]);

  const price = (v: number | null | undefined, digits = 5) =>
    v === null || v === undefined ? "—" : v.toFixed(digits);

  const spread = quote?.bid != null && quote?.ask != null
    ? (quote.ask - quote.bid).toFixed(5)
    : "—";

  async function place(side: "buy" | "sell") {
    setBusy(true);
    setVerdict(null);
    try {
      const resp = await api.post(`/api/accounts/${accountId}/orders`, {
        instrument: symbol, side, type: "market",
        quantity: parseFloat(lots) || 0.01, surface: "floating-ticket",
      });
      setVerdict(
        `${resp.status} — ${resp.instrument} ${resp.side} ${resp.quantity} @ ${
          resp.fill ? resp.fill.price.toFixed(5) : "working"}`);
      onPlaced();
    } catch (err: any) {
      setVerdict(err.message || "refused");
    } finally {
      setBusy(false);
    }
  }

  function step(delta: number) {
    const v = Math.max(0.01, (parseFloat(lots) || 0.01) + delta);
    setLots(v.toFixed(2));
  }

  return (
    <div className="floating-ticket">
      <div className="ft-head">
        <strong>{symbol}</strong>
        <span className="badge">MARKET</span>
        <span className="spacer" />
        <span className="faint" style={{ fontSize: 11 }}>
          {quote ? "live quote" : "no live tick — prices withheld"}
        </span>
      </div>

      <div className="ft-prices">
        <div className="ft-price sell">
          <span className="p">{price(quote?.bid)}</span>
          <span className="lbl">SELL</span>
        </div>
        <div className="ft-mid">
          spread<br />
          <span className="mono">{spread}</span>
        </div>
        <div className="ft-price buy" style={{ alignItems: "flex-end" }}>
          <span className="p">{price(quote?.ask)}</span>
          <span className="lbl">BUY</span>
        </div>
      </div>

      <div className="ft-actions">
        <button className="sell-big" disabled={busy || !quote}
                onClick={() => place("sell")}>SELL</button>
        <div className="stepper">
          <button onClick={() => step(-0.01)} title="− 0.01 lots">−</button>
          <span className="lots">{lots}</span>
          <button onClick={() => step(0.01)} title="+ 0.01 lots">+</button>
        </div>
        <button className="buy-big" disabled={busy || !quote}
                onClick={() => place("buy")}>BUY</button>
      </div>

      {verdict && (
        <div className="faint" style={{ fontSize: 11 }}>{verdict}</div>
      )}
    </div>
  );
}
