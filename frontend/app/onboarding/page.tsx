"use client";

/**
 * Onboarding (Plan §35.1, §44.2, §54.2) — the paper-first flow.
 *
 * The first account is paper (§54.2: paper is not a bolted-on mode; it IS
 * a venue — the default one). The attestations are explicit: API trading
 * stays off until the user turns it on, and the rails that protect the
 * account are named before the first order, not after the first
 * surprise.
 */

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, clearToken, messageOf } from "@/lib/api";

const RAILS = [
  ["allowlist", "only the instruments you allow — exits always pass"],
  ["position cap", "at most N open positions (default 5)"],
  ["daily loss", "entries stop at the day's loss limit (default 5%)"],
  ["duplicate", "a replayed order never trades twice"],
  ["hours", "the venue's session, from metadata"],
  ["ceiling", "the orders-per-day runaway-bot cap"],
  ["kill switch", "checked LAST — nothing races it (D8)"],
];

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [label, setLabel] = useState("my paper account");
  const [accountId, setAccountId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [me, setMe] = useState<{ email: string; is_operator: boolean } | null>(null);

  useEffect(() => {
    // already onboarded? straight to the terminal. Not signed in? the login
    // screen owns credentials — this page used to sign a `trader@localhost`
    // account up silently with a fixed password, which handed anyone who
    // opened the URL an account with a password in the repository.
    api.get("/api/auth/me").then(setMe).catch(() => { /* the accounts call below decides */ });
    api.get("/api/accounts").then((rows) => {
      if (rows.length) router.push("/trade");
    }).catch(() => router.replace("/login"));
  }, [router]);

  async function create() {
    setBusy(true);
    setError(null);
    try {
      const account = await api.post("/api/accounts", {
        label, venue: "paper", environment: "paper",
      });
      setAccountId(account.id);
      setStep(1);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function attest(key: "api_enabled" | "bots_allowed" | "copying_allowed", value: boolean) {
    if (!accountId) return;
    await api.patch(`/api/accounts/${accountId}`, { attestations: { [key]: value } });
  }

  return (
    <div className="center-screen">
      <div className="card" style={{ width: "min(560px, 94vw)" }}>
        <h1>Welcome to Emporion Chronos</h1>
        <div className="sub">
          The paper venue is the default (§54.2): every surface you learn here —
          the ticket, the rails, the journal — transfers to live without
          learning anything new.
        </div>

        {me && (
          <div className="faint" style={{ fontSize: 11, marginBottom: 14,
                                          display: "flex", gap: 8, alignItems: "center" }}>
            <span>signed in as {me.email}</span>
            <span className="spacer" style={{ flex: 1 }} />
            <button type="button" style={{ padding: "2px 8px", fontSize: 11 }}
                    onClick={() => { clearToken(); window.location.href = "/login"; }}>
              switch account
            </button>
          </div>
        )}

        {me?.is_operator && (
          <div className="dim" style={{ fontSize: 11, marginBottom: 14,
                                        borderLeft: "2px solid var(--accent)", paddingLeft: 8 }}>
            You are this deployment&apos;s <strong>operator</strong>: audit
            verification, instrument proposals and the platform kill switch are
            open to you. Set <code>EMPORION_ALLOW_FIRST_USER_OPERATOR=false</code>{" "}
            so no later signup inherits it.
          </div>
        )}

        <ol className="steps">
          <li className={step >= 1 ? "done" : ""}>
            <strong>Your first account is paper.</strong>
            {step === 0 && (
              <div style={{ marginTop: 8 }}>
                <input value={label} onChange={(e) => setLabel(e.target.value)}
                       placeholder="account label" />
                <button className="primary" style={{ marginTop: 10, width: "100%", padding: 9 }}
                        disabled={busy} onClick={create}>
                  Create the paper account
                </button>
                {error && <div className="error" style={{ marginTop: 8 }}>
                  {error} — <a href="/login">sign in first</a> if you already have an account
                </div>}
              </div>
            )}
            {step >= 1 && <div className="dim" style={{ marginTop: 4 }}>✓ {label} created</div>}
          </li>

          <li className={step >= 1 ? "done" : ""}>
            <strong>Attestations — the account starts read-only (§44.2).</strong>
            {step >= 1 && (
              <div style={{ marginTop: 8, display: "grid", gap: 6 }}>
                <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input type="checkbox" style={{ width: 16 }}
                         onChange={(e) => attest("api_enabled", e.target.checked)} />
                  <span>API trading — orders from the ticket and this terminal</span>
                </label>
                <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input type="checkbox" style={{ width: 16 }}
                         onChange={(e) => attest("bots_allowed", e.target.checked)} />
                  <span>Bots — Pine scripts and automation</span>
                </label>
                <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input type="checkbox" style={{ width: 16 }}
                         onChange={(e) => attest("copying_allowed", e.target.checked)} />
                  <span>Copying — this account may join or lead copy groups</span>
                </label>
              </div>
            )}
          </li>

          <li>
            <strong>Seven rails protect every order (§48.2), on every surface:</strong>
            <table className="grid" style={{ marginTop: 8 }}>
              <tbody>
                {RAILS.map(([rail, why]) => (
                  <tr key={rail}><td style={{ color: "var(--accent)", width: 110 }}>{rail}</td><td className="dim">{why}</td></tr>
                ))}
              </tbody>
            </table>
          </li>
        </ol>

        <button className="primary" style={{ width: "100%", padding: 10 }}
                disabled={step < 1}
                onClick={() => router.push("/trade")}>
          Open the terminal →
        </button>
      </div>
    </div>
  );
}
