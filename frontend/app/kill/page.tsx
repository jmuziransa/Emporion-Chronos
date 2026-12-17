"use client";

/**
 * The kill switch's quick page (Plan §26.1) — the PWA's one big red
 * button. Install the terminal on the phone; this page is one tap away
 * with both switches, always. The environment is named before the
 * switches, because a kill page that hides which account it stops is
 * not honest.
 */

import { useEffect, useState } from "react";
import KillSwitchWidget from "@/components/KillSwitchWidget";
import { api } from "@/lib/api";

export default function KillPage() {
  const [accounts, setAccounts] = useState<any[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);

  useEffect(() => {
    api.get("/api/accounts").then((rows) => {
      setAccounts(rows);
      const saved = Number(window.localStorage.getItem("emporion.account"));
      setAccountId(rows.some((a: any) => a.id === saved) ? saved : rows[0]?.id ?? null);
    }).catch(() => {
      window.location.href = "/login";
    });
  }, []);

  const account = accounts.find((a) => a.id === accountId);

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <span className="dim">kill switch</span>
        <span className="spacer" />
        <a href="/" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>← terminal</a>
      </div>
      <div className="center-screen">
        <div className="card" style={{ width: "min(480px, 94vw)" }}>
          <h1>Both switches, one tap</h1>
          <div className="sub">
            Stop-intents halts new entries (exits still pass). Flatten closes every
            open position NOW. Both survive restarts; release is deliberate.
          </div>

          {account ? (
            <>
              <div style={{ marginBottom: 12, display: "flex", gap: 8, alignItems: "center" }}>
                <select value={accountId ?? ""} style={{ flex: 1 }}
                        onChange={(e) => setAccountId(Number(e.target.value))}>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.label} — {a.venue}</option>
                  ))}
                </select>
                <span className={`badge env-${account.environment}`}>
                  {account.environment.toUpperCase()}
                </span>
              </div>
              <KillSwitchWidget accountId={accountId} />
            </>
          ) : (
            <div className="empty">loading accounts…</div>
          )}
        </div>
      </div>
    </>
  );
}
