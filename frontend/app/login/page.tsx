"use client";

/**
 * The door (§23.1): sign in, or create the first account on a deployment.
 *
 * Four things the form has to get right, because the API enforces them:
 *
 *  - **an answer is not a redirect.** A wrong password is `401 "invalid
 *    credentials"`, a duplicate email is `409`, a short password is `422`.
 *    All three used to arrive as a reload of this page (the client
 *    redirected on every 401) or as a JSON blob, so "sign in" looked broken
 *    rather than wrong. The API client no longer redirects on `/api/auth/*`,
 *    and this form reads every shape it can return.
 *  - **an enrolled second factor.** `401 {rail: "2fa"}` means the password
 *    was right; the code field appears and the retry carries `totp_code`.
 *  - **throttling.** `429 {rail: "rate_limit"}` carries the wait; the form
 *    shows it instead of blaming the password.
 *  - **where the account goes next.** An account with no accounts yet
 *    belongs in onboarding, not on a trade screen with nothing on it.
 */

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, api, fieldErrors, getToken, messageOf, setToken } from "@/lib/api";

type Mode = "signin" | "signup";
type Problems = Partial<Record<"email" | "password" | "confirm" | "totp" | "form", string>>;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MIN_PASSWORD = 8;

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [totp, setTotp] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [reveal, setReveal] = useState(false);
  const [problems, setProblems] = useState<Problems>({});
  const [busy, setBusy] = useState(false);
  const emailRef = useRef<HTMLInputElement | null>(null);

  // Already signed in? the door is not where you are going. The form still
  // renders first — a static "checking your session…" screen is a dead end
  // if the bundle is slow, and the redirect wins the race anyway.
  useEffect(() => {
    if (!getToken()) return;
    api.get("/api/auth/me")
      .then(() => router.replace("/trade"))
      .catch(() => { /* the token is stale: sign in again */ });
  }, [router]);

  useEffect(() => { emailRef.current?.focus(); }, [mode]);

  function switchTo(next: Mode) {
    setMode(next);
    setConfirm("");
    setTotp("");
    setNeedsCode(false);
    setProblems({});
  }

  function validate(): Problems {
    const found: Problems = {};
    if (!email.trim()) found.email = "enter your email address";
    else if (!EMAIL.test(email.trim())) found.email = "that is not a valid email address";
    if (!password) found.password = "enter your password";
    else if (mode === "signup" && password.length < MIN_PASSWORD) {
      found.password = `at least ${MIN_PASSWORD} characters`;
    }
    if (mode === "signup" && confirm !== password) {
      found.confirm = "the two passwords do not match";
    }
    if (mode === "signin" && needsCode && !totp.trim()) {
      found.totp = "enter the 6-digit code from your authenticator";
    }
    return found;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;

    const found = validate();
    setProblems(found);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      const path = mode === "signup" ? "/api/auth/signup" : "/api/auth/login";
      const body: Record<string, unknown> = {
        email: email.trim().toLowerCase(),
        password,
      };
      if (mode === "signin" && needsCode) body.totp_code = totp.trim();

      const who = await api.post(path, body);
      setToken(who.token);

      // a brand-new account has nothing to trade yet: onboarding creates the
      // paper account and asks for the attestations
      const accounts = await api.get("/api/accounts").catch(() => []);
      router.replace(Array.isArray(accounts) && accounts.length ? "/trade" : "/onboarding");
    } catch (err) {
      const rail = err instanceof ApiError ? err.rejection : null;

      if (rail?.rail === "2fa") {
        setNeedsCode(true);
        setProblems({ totp: rail.reason || "this account has two-factor authentication" });
      } else if (rail?.rail === "rate_limit") {
        // the remedy already carries the wait in seconds
        setProblems({ form: `${rail.reason} — ${rail.remedy}` });
      } else if (err instanceof ApiError && err.status === 409) {
        setProblems({
          email: "that email is already registered",
          form: "that email already has an account — sign in with it instead",
        });
        setMode("signin");
        setConfirm("");
      } else if (err instanceof ApiError && err.status === 422) {
        const fields = fieldErrors(err);
        setProblems({
          email: fields.email,
          password: fields.password,
          form: fields.email || fields.password ? undefined : messageOf(err),
        });
      } else if (err instanceof ApiError && err.status === 401) {
        // wrong password — the same message for an address nobody owns, on
        // purpose (§21: a door must not say who lives here)
        setProblems({ password: "wrong email or password" });
      } else {
        setProblems({ form: messageOf(err) });
      }
    } finally {
      setBusy(false);
    }
  }

  const signup = mode === "signup";

  return (
    <div className="center-screen">
      <form className="card" onSubmit={submit} noValidate>
        <h1>Emporion Chronos</h1>
        <div className="sub">
          The honest terminal — the chart, the ticket, the record.
        </div>

        <div className="tabs" role="tablist" aria-label="sign in or create an account"
             style={{ marginBottom: 16, borderBottom: "1px solid var(--border)" }}>
          <button type="button" role="tab" aria-selected={!signup}
                  className={!signup ? "active" : ""} onClick={() => switchTo("signin")}>
            Sign in
          </button>
          <button type="button" role="tab" aria-selected={signup}
                  className={signup ? "active" : ""} onClick={() => switchTo("signup")}>
            Create account
          </button>
        </div>

        <div className="field">
          <label className="faint" htmlFor="email">Email</label>
          <input id="email" ref={emailRef} type="email" value={email} required
                 placeholder="you@example.com" autoComplete="username"
                 aria-invalid={Boolean(problems.email)}
                 onChange={(e) => { setEmail(e.target.value); setProblems({ ...problems, email: undefined, form: undefined }); }} />
          {problems.email && <div className="error" style={{ fontSize: 11, marginTop: 4 }}>{problems.email}</div>}
        </div>

        <div className="field">
          <label className="faint" htmlFor="password">Password</label>
          <div style={{ display: "flex", gap: 6 }}>
            <input id="password" type={reveal ? "text" : "password"} value={password} required
                   autoComplete={signup ? "new-password" : "current-password"}
                   aria-invalid={Boolean(problems.password)}
                   onChange={(e) => { setPassword(e.target.value); setProblems({ ...problems, password: undefined, form: undefined }); }} />
            <button type="button" onClick={() => setReveal(!reveal)}
                    title={reveal ? "hide the password" : "show the password"}
                    style={{ flex: "0 0 auto", padding: "5px 8px", fontSize: 11 }}>
              {reveal ? "hide" : "show"}
            </button>
          </div>
          {problems.password
            ? <div className="error" style={{ fontSize: 11, marginTop: 4 }}>{problems.password}</div>
            : signup && <div className="faint" style={{ fontSize: 11, marginTop: 4 }}>
                at least {MIN_PASSWORD} characters
              </div>}
        </div>

        {signup && (
          <div className="field">
            <label className="faint" htmlFor="confirm">Password again</label>
            <input id="confirm" type={reveal ? "text" : "password"} value={confirm} required
                   autoComplete="new-password" aria-invalid={Boolean(problems.confirm)}
                   onChange={(e) => { setConfirm(e.target.value); setProblems({ ...problems, confirm: undefined }); }} />
            {problems.confirm && <div className="error" style={{ fontSize: 11, marginTop: 4 }}>{problems.confirm}</div>}
          </div>
        )}

        {needsCode && !signup && (
          <div className="field">
            <label className="faint" htmlFor="totp">Authenticator code</label>
            <input id="totp" value={totp} inputMode="numeric" autoComplete="one-time-code"
                   placeholder="123456" aria-invalid={Boolean(problems.totp)}
                   onChange={(e) => { setTotp(e.target.value); setProblems({ ...problems, totp: undefined, form: undefined }); }} />
            <div className={problems.totp ? "error" : "faint"} style={{ fontSize: 11, marginTop: 4 }}>
              {problems.totp ?? "this account has two-factor authentication enabled"}
            </div>
          </div>
        )}

        {problems.form && (
          <div className="error" style={{ marginBottom: 12, fontSize: 12 }}>{problems.form}</div>
        )}

        <button className="primary" style={{ width: "100%", padding: 10 }} disabled={busy}>
          {busy
            ? (signup ? "Creating the account…" : "Signing in…")
            : (signup ? "Create account" : needsCode ? "Sign in with code" : "Sign in")}
        </button>

        <div className="faint" style={{ fontSize: 11, marginTop: 10, textAlign: "center" }}>
          {signup
            ? "the first account on a fresh deployment owns it — turn EMPORION_ALLOW_FIRST_USER_OPERATOR off once it exists"
            : "no account yet? create one — it starts on the paper venue, read-only until you attest API trading"}
        </div>

        {signup && (
          <div className="faint" style={{ fontSize: 11, marginTop: 6, textAlign: "center" }}>
            you can enroll an authenticator afterwards in Settings → Security
          </div>
        )}
      </form>
    </div>
  );
}
