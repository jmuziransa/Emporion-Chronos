"use client";

/**
 * The door (§23.1): sign in, or create the account that owns this
 * deployment.
 *
 * Every outcome is visible, because "nothing happened" is the worst thing a
 * form can do:
 *
 *  - a click always changes what is on the screen — a busy label, a message,
 *    or a success state that names where you are going;
 *  - a wrong password is `401 "invalid credentials"`, a duplicate email is
 *    `409`, a short one is `422` with the field named — all shown, none of
 *    them reloading the page (the API client no longer redirects on
 *    `/api/auth/*`, which used to wipe the form and the reason);
 *  - an enrolled second factor (`401 {rail: "2fa"}`) opens the code field and
 *    the retry carries `totp_code`;
 *  - throttling (`429 {rail: "rate_limit"}`) shows the wait instead of
 *    blaming the password;
 *  - success leaves with a **document navigation** (`location.assign`), not
 *    only the client router — inside a preview iframe a router call that goes
 *    nowhere looks exactly like a dead button.
 */

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, api, clearToken, fieldErrors, getToken, messageOf, setToken } from "@/lib/api";

type Mode = "signin" | "signup";
type Field = "email" | "password" | "confirm" | "totp";
type Problems = Partial<Record<Field | "form" | "notice", string>>;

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
  const [leaving, setLeaving] = useState<string | null>(null);
  const inputs = {
    email: useRef<HTMLInputElement | null>(null),
    password: useRef<HTMLInputElement | null>(null),
    confirm: useRef<HTMLInputElement | null>(null),
    totp: useRef<HTMLInputElement | null>(null),
  };

  // The API sends you here when it rejects a token; say which call and why,
  // instead of appearing for no reason.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const expired = params.get("expired");
    if (expired) {
      const why = params.get("why");
      setProblems({
        notice:
          `your session ended on ${expired.startsWith("/api/") ? expired : "the terminal"}`
          + (why ? ` (${why})` : "") + " — sign in again",
      });
    }
  }, []);

  // Already signed in? the door is not where you are going. The form renders
  // first — a static "checking your session…" screen is a dead end if the
  // bundle is slow, and the redirect wins the race anyway.
  useEffect(() => {
    const atMount = getToken();
    if (!atMount) return;
    api.get("/api/auth/me", { quiet: true })
      .then(() => window.location.replace("/trade"))
      .catch(() => {
        // A rejected token is not a session — but only drop **that** token.
        // This call is in flight while the form is usable: clearing whatever
        // is in storage when it lands deleted the token the user had just
        // been given, and the app then opened every screen unauthenticated
        // ("signed in, then immediately signed out").
        if (getToken() === atMount) clearToken();
      });
  }, []);

  useEffect(() => { inputs.email.current?.focus(); }, [mode]);   // eslint-disable-line react-hooks/exhaustive-deps

  function switchTo(next: Mode) {
    setMode(next);
    setConfirm("");
    setTotp("");
    setNeedsCode(false);
    setProblems({});
  }

  function clear(...fields: (Field | "form")[]) {
    setProblems((current) => {
      const next = { ...current };
      for (const field of fields) delete next[field];
      return next;
    });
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
    if (Object.keys(found).length) {
      found.form = "check the fields above — nothing was sent yet";
    }
    return found;
  }

  function focusFirst(found: Problems) {
    const order: Field[] = ["email", "password", "confirm", "totp"];
    const first = order.find((field) => found[field]);
    if (first) inputs[first].current?.focus();
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || leaving) return;

    const found = validate();
    setProblems(found);
    if (found.form) {
      focusFirst(found);
      return;
    }

    setBusy(true);
    try {
      const path = mode === "signup" ? "/api/auth/signup" : "/api/auth/login";
      const body: Record<string, unknown> = {
        email: email.trim().toLowerCase(),
        password,
      };
      if (mode === "signin" && needsCode) body.totp_code = totp.trim();

      const who = await api.post(path, body);

      try {
        setToken(who.token);
      } catch {
        // a sandboxed iframe or a private window can refuse storage; say so
        // rather than signing in and immediately looking signed out
        setProblems({ form: "this browser is blocking site storage, so the session cannot be kept — open the terminal in its own tab and try again" });
        return;
      }

      // a brand-new account has nothing to trade yet: onboarding creates the
      // paper account and asks for the attestations. `quiet` because a 401 on
      // this *cosmetic* check must not send the browser back to the door with
      // the token it has just been given.
      const accounts = await api.get("/api/accounts", { quiet: true }).catch(() => []);
      const destination = Array.isArray(accounts) && accounts.length ? "/trade" : "/onboarding";

      setLeaving(destination === "/onboarding" ? "opening onboarding…" : "opening the terminal…");
      // a real navigation: it cannot be swallowed by the client router, and it
      // makes sure the first page reads the token that was just written
      window.setTimeout(() => window.location.assign(destination), 220);
    } catch (err) {
      const rail = err instanceof ApiError ? err.rejection : null;

      if (rail?.rail === "2fa") {
        setNeedsCode(true);
        setProblems({ notice: rail.reason || "this account has two-factor authentication" });
        window.setTimeout(() => inputs.totp.current?.focus(), 0);
      } else if (rail?.rail === "rate_limit") {
        setProblems({ form: `${rail.reason} — ${rail.remedy}` });
      } else if (err instanceof ApiError && err.status === 409) {
        setMode("signin");
        setConfirm("");
        setProblems({
          email: "that email is already registered",
          form: "that email already has an account — sign in with it instead",
        });
      } else if (err instanceof ApiError && err.status === 422) {
        const fields = fieldErrors(err);
        setProblems({
          email: fields.email,
          password: fields.password,
          form: fields.email || fields.password ? "the core refused a field — see above" : messageOf(err),
        });
      } else if (err instanceof ApiError && err.status === 401) {
        // one message for a wrong password and for an address nobody owns, on
        // purpose (§21: a door must not say who lives here)
        setProblems({ password: "wrong email or password" });
        window.setTimeout(() => inputs.password.current?.focus(), 0);
      } else {
        setProblems({ form: messageOf(err) });
      }
    } finally {
      setBusy(false);
    }
  }

  const signup = mode === "signup";
  const submitLabel = signup
    ? "Create account"
    : needsCode ? "Sign in with code" : "Sign in";

  return (
    <div className="auth-screen">
      <form className="auth-card" onSubmit={submit} noValidate>
        <div className="auth-mark">
          <div className="glyph" aria-hidden="true">EC</div>
          <div className="name">
            Emporion Chronos
            <span>the honest terminal</span>
          </div>
        </div>

        <h1 className="auth-title">{signup ? "Create your account" : "Welcome back"}</h1>
        <p className="auth-lead">
          {signup
            ? "One account on this deployment. It starts on the paper venue, read-only until you attest API trading."
            : "Sign in to the chart, the ticket and the record."}
        </p>

        <div className="auth-switch" role="tablist" aria-label="sign in or create an account">
          <button type="button" role="tab" aria-selected={!signup}
                  className={!signup ? "active" : ""}
                  onClick={() => switchTo("signin")}>
            Sign in
          </button>
          <button type="button" role="tab" aria-selected={signup}
                  className={signup ? "active" : ""}
                  onClick={() => switchTo("signup")}>
            Create account
          </button>
        </div>

        {problems.form && <div className="auth-banner" role="alert">{problems.form}</div>}
        {!problems.form && problems.notice && (
          <div className="auth-banner notice" role="status">{problems.notice}</div>
        )}

        <div className="auth-field">
          <label htmlFor="email">Email</label>
          <input id="email" ref={inputs.email} name="email" type="email" value={email}
                 required placeholder="you@example.com" autoComplete="username"
                 autoCapitalize="none" spellCheck={false}
                 aria-invalid={Boolean(problems.email)}
                 onChange={(e) => { setEmail(e.target.value); clear("email", "form"); }} />
          {problems.email && <div className="problem">{problems.email}</div>}
        </div>

        <div className="auth-field">
          <label htmlFor="password">Password</label>
          <div className="row">
            <input id="password" ref={inputs.password} name="password"
                   type={reveal ? "text" : "password"} value={password} required
                   autoComplete={signup ? "new-password" : "current-password"}
                   aria-invalid={Boolean(problems.password)}
                   onChange={(e) => { setPassword(e.target.value); clear("password", "form"); }} />
            <button type="button" onClick={() => setReveal(!reveal)}
                    aria-label={reveal ? "hide the password" : "show the password"}>
              {reveal ? "hide" : "show"}
            </button>
          </div>
          {problems.password
            ? <div className="problem">{problems.password}</div>
            : signup && <div className="hint">at least {MIN_PASSWORD} characters — a sentence is better than a word</div>}
        </div>

        {signup && (
          <div className="auth-field">
            <label htmlFor="confirm">Password again</label>
            <input id="confirm" ref={inputs.confirm} name="confirm"
                   type={reveal ? "text" : "password"} value={confirm} required
                   autoComplete="new-password" aria-invalid={Boolean(problems.confirm)}
                   onChange={(e) => { setConfirm(e.target.value); clear("confirm", "form"); }} />
            {problems.confirm && <div className="problem">{problems.confirm}</div>}
          </div>
        )}

        {needsCode && !signup && (
          <div className="auth-field">
            <label htmlFor="totp">Authenticator code</label>
            <input id="totp" ref={inputs.totp} name="totp" value={totp}
                   inputMode="numeric" autoComplete="one-time-code" placeholder="123456"
                   aria-invalid={Boolean(problems.totp)}
                   onChange={(e) => { setTotp(e.target.value); clear("totp", "form"); }} />
            <div className={problems.totp ? "problem" : "hint"}>
              {problems.totp ?? "this account has two-factor authentication enabled"}
            </div>
          </div>
        )}

        {leaving ? (
          <div className="auth-done" role="status">✓ signed in — {leaving}</div>
        ) : (
          <button className="primary auth-submit" disabled={busy}>
            {busy
              ? (signup ? "Creating the account…" : "Signing in…")
              : submitLabel}
          </button>
        )}

        <div className="auth-foot">
          {signup
            ? "you can enroll an authenticator afterwards in Settings → Security"
            : "first time here? create the account — it owns this deployment"}
        </div>
      </form>
    </div>
  );
}
