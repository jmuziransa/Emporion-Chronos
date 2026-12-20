"use client";

/**
 * Sign in (Plan §23.1).
 *
 * Three things the form has to survive, because the API now enforces them:
 *
 *  - **an enrolled second factor.** `POST /api/auth/login` answers
 *    `401 {rail: "2fa"}` when the account has an authenticator; the form
 *    reveals the code field and retries with `totp_code`. Without this the
 *    only visible outcome was "wrong email or password", which is both
 *    untrue and a dead end.
 *  - **throttling.** `429 {rail: "rate_limit"}` carries the reason and the
 *    wait; the form shows the wait rather than calling it a bad password.
 *  - **the first run.** The first signup owns the deployment when the
 *    backend allows it, so the form says so instead of leaving the operator
 *    flag to be discovered by accident.
 */

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, api, setToken } from "@/lib/api";

type Rail = { rail: string; reason: string; remedy: string; retry_after_s?: number };

function railOf(err: unknown): Rail | null {
  if (err instanceof ApiError) return err.rejection as Rail | null;
  return null;
}

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // a signup shortcut for the very first run (the onboarding flow links here)
  const [signup, setSignup] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const path = signup ? "/api/auth/signup" : "/api/auth/login";
      const body: Record<string, unknown> = { email, password };
      if (!signup && needsCode && totp) body.totp_code = totp;

      const resp = await api.post(path, body);
      setToken(resp.token);
      // the operator flag is a fact about this deployment, not a badge
      if (resp.is_operator) {
        setNotice(
          "This account is the deployment's operator: audit verification, " +
          "instrument proposals and the platform kill switch are open to it.",
        );
      }
      router.push("/trade");
    } catch (err) {
      const rail = railOf(err);
      if (rail?.rail === "2fa") {
        setNeedsCode(true);
        setError(rail.remedy || "enter the code from your authenticator");
      } else if (rail?.rail === "rate_limit") {
        setError(`${rail.reason}. ${rail.remedy}`);
      } else if (err instanceof ApiError && err.status === 401) {
        setError(signup ? String(err.message) : "wrong email or password");
      } else if (err instanceof ApiError && err.status === 409) {
        setError("that email is already registered — sign in instead");
        setSignup(false);
      } else {
        setError(String((err as Error).message ?? err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center-screen">
      <form className="card" onSubmit={submit}>
        <h1>Emporion Chronos</h1>
        <div className="sub">The honest terminal — the chart, the ticket, the record.</div>

        <div className="field">
          <label className="faint" htmlFor="email">Email</label>
          <input id="email" type="email" value={email} required
                 placeholder="you@example.com" autoComplete="username"
                 onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="field">
          <label className="faint" htmlFor="password">Password</label>
          <input id="password" type="password" value={password} required
                 minLength={8} autoComplete={signup ? "new-password" : "current-password"}
                 onChange={(e) => setPassword(e.target.value)} />
        </div>

        {needsCode && !signup && (
          <div className="field">
            <label className="faint" htmlFor="totp">Authenticator code</label>
            <input id="totp" value={totp} inputMode="numeric" autoComplete="one-time-code"
                   placeholder="123456" onChange={(e) => setTotp(e.target.value)} />
            <div className="faint" style={{ fontSize: 11 }}>
              this account has two-factor authentication enabled
            </div>
          </div>
        )}

        {error && <div className="error" style={{ marginBottom: 12 }}>{error}</div>}
        {notice && <div className="dim" style={{ marginBottom: 12 }}>{notice}</div>}

        <button className="primary" style={{ width: "100%", padding: 10 }} disabled={busy}>
          {signup ? "Create account" : "Sign in"}
        </button>
        <button type="button"
                style={{ width: "100%", marginTop: 8, background: "none",
                         border: "none", color: "var(--text-dim)" }}
                onClick={() => { setSignup(!signup); setError(null); setNeedsCode(false); }}>
          {signup ? "I already have an account" : "First run? Create an account"}
        </button>
        {signup && (
          <div className="faint" style={{ fontSize: 11, marginTop: 8 }}>
            the first account on a fresh deployment becomes its operator —
            turn <code>EMPORION_ALLOW_FIRST_USER_OPERATOR</code> off afterwards
          </div>
        )}
      </form>
    </div>
  );
}
