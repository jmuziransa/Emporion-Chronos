"use client";

/**
 * The right-hand panels (Plan §35.3) — positions, orders, journal, alerts.
 * Every number carries its confidence word (§55.6); live updates arrive on
 * the account's SSE stream, and the panels re-read state — they never
 * guess (§35.4).
 */

import { useCallback, useEffect, useState } from "react";
import { api, stream } from "@/lib/api";
import { useSettings } from "@/lib/settings";

export function PositionsPanel({ accountId, refreshKey }: { accountId: number; refreshKey: number }) {
  const [rows, setRows] = useState<any[]>([]);

  const load = useCallback(async () => {
    try {
      setRows(await api.get(`/api/accounts/${accountId}/positions`));
    } catch { /* the stream will bring the next state */ }
  }, [accountId]);

  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => {
    return stream(`/api/accounts/${accountId}/stream`, () => load());
  }, [accountId, load]);

  if (!rows.length) return <div className="empty">no open positions</div>;
  return (
    <table className="grid">
      <thead>
        <tr><th>Symbol</th><th>Qty</th><th>Avg</th><th>Truth</th></tr>
      </thead>
      <tbody>
        {rows.map((p) => (
          <tr key={p.instrument}>
            <td>{p.instrument}</td>
            <td className={p.qty > 0 ? "up" : "down"}>{p.qty.toFixed(2)}</td>
            <td>{p.avg_price?.toFixed(5) ?? "—"}</td>
            <td><span className={`badge lbl-${p.truth_label}`}>{p.truth_label}</span></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function OrdersPanel({ accountId, refreshKey }: { accountId: number; refreshKey: number }) {
  const [rows, setRows] = useState<any[]>([]);

  const load = useCallback(async () => {
    try {
      setRows(await api.get(`/api/accounts/${accountId}/orders`));
    } catch { /* retried on the next event */ }
  }, [accountId]);

  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => {
    return stream(`/api/accounts/${accountId}/stream`, () => load());
  }, [accountId, load]);

  async function cancel(id: number) {
    try {
      await api.post(`/api/orders/${id}/cancel`);
    } catch { /* the reload shows the venue's truth */ }
    load();
  }

  if (!rows.length) return <div className="empty">no orders yet</div>;
  return (
    <table className="grid">
      <thead>
        <tr><th>Instrument</th><th>Side</th><th>Qty</th><th>Status</th><th></th></tr>
      </thead>
      <tbody>
        {rows.map((o) => (
          <tr key={o.id}>
            <td>{o.instrument}</td>
            <td className={o.side === "buy" ? "up" : "down"}>{o.side}</td>
            <td>{o.quantity.toFixed(2)}</td>
            <td title={o.reject_reason ?? ""}
                className={o.status === "rejected" ? "error" : ""}>{o.status}</td>
            <td>
              {(o.status === "working" || o.status === "dispatched") && (
                <button style={{ padding: "2px 8px", fontSize: 11 }} onClick={() => cancel(o.id)}>
                  cancel
                </button>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function JournalPanel({ accountId }: { accountId: number }) {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => {
    api.get(`/api/journal?account_id=${accountId}`).then(setRows).catch(() => {});
  }, [accountId]);

  if (!rows.length) return <div className="empty">the journal feeds live from fills (§17.1)</div>;
  return (
    <table className="grid">
      <thead>
        <tr><th>Time</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Price</th><th>Src</th></tr>
      </thead>
      <tbody>
        {rows.map((e) => (
          <tr key={e.id}>
            <td className="faint">{new Date(e.ts).toLocaleTimeString()}</td>
            <td>{e.instrument}</td>
            <td className={e.side === "buy" ? "up" : "down"}>{e.side}</td>
            <td>{e.qty.toFixed(2)}</td>
            <td>{e.entry_price?.toFixed(5)}</td>
            <td className="faint">{e.source}{e.replay ? " (replay)" : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function AlertFeed() {
  const [rows, setRows] = useState<any[]>([]);
  const settings = useSettings();
  useEffect(() => {
    return stream("/api/news/alerts/stream", (payload) => {
      setRows((prev) => [payload, ...prev].slice(0, 100));
      // the platform settings' "Push notifications": the browser's own
      // notification surface, only when the user granted it
      if (settings.platform.pushNotifications &&
          typeof Notification !== "undefined" &&
          Notification.permission === "granted") {
        try {
          new Notification(`Emporion — ${payload.kind ?? "alert"}`, {
            body: String(payload.title ?? payload.detail ?? ""),
          });
        } catch { /* some browsers require a service worker; silent */ }
      }
    });
  }, [settings.platform.pushNotifications]);
  if (!rows.length) return <div className="empty">no alerts — the feed is live</div>;
  return (
    <div>
      {rows.map((a, i) => (
        <div key={a.delivery_id ?? i}
             className={`alert-item ${a.classification ?? ""}`}>
          <span className="kind">{a.classification ?? "alert"}</span>
          <span className="dim"> {a.subject ?? a.title ?? ""}</span>
          {a.message && <div className="faint" style={{ marginTop: 2 }}>{a.message}</div>}
          {a.deep_link && <div style={{ marginTop: 2 }}>
            <a href={a.deep_link} className="dim" style={{ fontSize: 11 }}>open →</a>
          </div>}
        </div>
      ))}
    </div>
  );
}
