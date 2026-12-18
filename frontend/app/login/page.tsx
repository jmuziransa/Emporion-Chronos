"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("trader@example.com");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // a signup shortcut for the very first run (the onboarding flow links here)
  const [signup, setSignup] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const path = signup ? "/api/auth/signup" : "/api/auth/login";
      const body = signup ? { email, password } : { email, password };
      const resp = await api.post(path, body);
      setToken(resp.token);
      router.push("/trade");
    } catch (err: any) {
      setError(err.status === 401 ? "wrong email or password" : String(err.message));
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
                 onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="field">
          <label className="faint" htmlFor="password">Password</label>
          <input id="password" type="password" value={password} required minLength={8}
                 onChange={(e) => setPassword(e.target.value)} />
        </div>

        {error && <div className="error" style={{ marginBottom: 12 }}>{error}</div>}

        <button className="primary" style={{ width: "100%", padding: 10 }} disabled={busy}>
          {signup ? "Create account" : "Sign in"}
        </button>
        <button type="button" style={{ width: "100%", marginTop: 8, background: "none", border: "none", color: "var(--text-dim)" }}
                onClick={() => { setSignup(!signup); setError(null); }}>
          {signup ? "I already have an account" : "First run? Create an account"}
        </button>
      </form>
    </div>
  );
}
