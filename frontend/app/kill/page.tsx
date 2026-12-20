"use client";

/**
 * The kill switch's quick page (Plan §26.1) — the PWA's one big red
 * button. Install the terminal on the phone; this page is one tap away
 * with both switches, always. The environment is named before the
 * switches, because a kill page that hides which account it stops is
 * not honest.
 */

import { useCallback, useEffect, useState } from "react";
import KillSwitchWidget from "@/components/KillSwitchWidget";
import LiveCeremony from "@/components/LiveCeremony";
import { api } from "@/lib/api";

import AppShell from "@/components/AppShell";
export default function KillPage() {
  const [accounts, setAccounts] = useState<any[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);

  const reload = useCallback(() => {
    api.get("/api/accounts").then((rows) => {
      setAccounts(rows);
      setAccountId((current) => (current && rows.some((a: any) => a.id === current)
        ? current
        : rows[0]?.id ?? null));
    }).catch(() => {
      window.location.href = "/login";
    });
  }, []);

  useEffect(() => {
    const saved = Number(window.localStorage.getItem("emporion.account"));
    if (saved) setAccountId(saved);
    reload();
  }, [reload]);

  const account = accounts.find((a) => a.id === accountId);

  return (
    <AppShell nav="kill" topbar={<>
        <strong>kill switch</strong>
        <span className="spacer" /></>}>
      <div className="center-screen" style={{ minHeight: "calc(100vh - 46px)" }}>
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
              {account.environment === "live" && (
                <LiveCeremony accountId={account.id} label={account.label}
                              livePermitted={Boolean(account.live_permitted)}
                              onChanged={reload} />
              )}
            </>
          ) : (
            <div className="empty">loading accounts…</div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
