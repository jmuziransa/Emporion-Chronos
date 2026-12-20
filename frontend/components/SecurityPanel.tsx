"use client";

/**
 * The security panel (§23.1, §23.3) — the UI for rules that already exist.
 *
 * The backend grew three things this terminal could not reach:
 *
 *  - **sessions that can be revoked.** `POST /api/auth/login` writes an
 *    `auth_sessions` row and every request checks it, so "log out" means
 *    something now. This panel lists the devices and signs one out.
 *  - **a second factor that login requires.** Enrolling without a UI meant
 *    the next login was a dead end: the API answered `rail: "2fa"` and the
 *    form said "wrong email or password". The flow lives here, and the
 *    secret is only stored once a code proves the authenticator works.
 *  - **the operator flag.** It decides who may verify the audit chain and
 *    halt the platform, so the panel says whether this account has it.
 *
 * Every row shows the request's real answer, including refusals: a rail
 * with a reason and a remedy, never a bare error.
 */

import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";

type Me = {
  id: number; email: string; display_name: string | null;
  is_operator: boolean; totp_enrolled: boolean;
};

type Session = {
  id: number; device: string; created_at: string; revoked_at: string | null;
};

function reasonOf(err: unknown): string {
  if (err instanceof ApiError) {
    const r = err.rejection;
    if (r) return `${r.reason}${r.remedy ? ` — ${r.remedy}` : ""}`;
    if (typeof err.detail?.detail === "string") return err.detail.detail;
    return err.message;
  }
  return String(err);
}

function when(iso: string): string {
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export default function SecurityPanel() {
  const [me, setMe] = useState<Me | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [error, setError] = useState<string | null>(null);

  // enrollment (the secret is a local draft until a code proves it)
  const [draft, setDraft] = useState<{ secret: string; uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [who, list] = await Promise.all([
        api.get("/api/auth/me"),
        api.get("/api/auth/sessions"),
      ]);
      setMe(who);
      setSessions(list ?? []);
      setError(null);
    } catch (err) {
      setError(reasonOf(err));
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function enroll() {
    setBusy(true);
    setError(null);
    try {
      const out = await api.post("/api/auth/totp/enroll", {});
      setDraft({ secret: out.secret, uri: out.otpauth_uri });
    } catch (err) {
      setError(reasonOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/auth/totp/verify", { secret: draft.secret, code });
      setDraft(null);
      setCode("");
      await load();
    } catch (err) {
      setError(reasonOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function disable() {
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/auth/totp/disable", { code });
      setCode("");
      await load();
    } catch (err) {
      setError(reasonOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(session: Session) {
    setBusy(true);
    setError(null);
    try {
      await api.delete(`/api/auth/sessions/${session.id}`);
      await load();
    } catch (err) {
      setError(reasonOf(err));
    } finally {
      setBusy(false);
    }
  }

  if (!me && !error) return <div className="faint">loading…</div>;

  return (
    <div className="settings-body">
      <div className="settings-row">
        <div>
          <div>{me?.display_name || me?.email || "this account"}</div>
          <div className="faint" style={{ fontSize: 11 }}>
            {me?.is_operator
              ? "operator — may verify the audit chain and halt the platform"
              : "not an operator — platform-wide actions are closed to this account"}
          </div>
        </div>
        <span className="dim">{me?.totp_enrolled ? "2FA on" : "2FA off"}</span>
      </div>

      {/* -- the second factor ---------------------------------------------- */}
      <div className="settings-row">
        <div>
          <div>Two-factor authentication</div>
          <div className="faint" style={{ fontSize: 11 }}>
            {me?.totp_enrolled
              ? "required at login and by the live-trading ceremony"
              : "add an authenticator code — login and the live ceremony will require it"}
          </div>
        </div>
        {!me?.totp_enrolled && !draft && (
          <button onClick={enroll} disabled={busy}>Enable</button>
        )}
        {me?.totp_enrolled && (
          <div style={{ display: "flex", gap: 6 }}>
            <input value={code} onChange={(e) => setCode(e.target.value)}
                   placeholder="123456" inputMode="numeric" style={{ width: 90 }} />
            <button onClick={disable} disabled={busy || code.length < 6}>Disable</button>
          </div>
        )}
      </div>

      {draft && (
        <div className="settings-row" style={{ display: "block" }}>
          <div style={{ marginBottom: 6 }}>Add this secret to your authenticator</div>
          <code style={{ fontSize: 12, wordBreak: "break-all" }}>{draft.secret}</code>
          <div className="faint" style={{ fontSize: 11, marginTop: 4 }}>
            the code below proves it works; the secret is not stored until then
          </div>
          <div style={{ display: "flex", gap: 6, marginTop: 8 }}>
            <input value={code} onChange={(e) => setCode(e.target.value)}
                   placeholder="code from the app" inputMode="numeric"
                   style={{ width: 140 }} />
            <button onClick={verify} disabled={busy || code.length < 6}>
              Verify and enable
            </button>
            <button onClick={() => { setDraft(null); setCode(""); }} disabled={busy}>
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* -- the devices ----------------------------------------------------- */}
      <div className="settings-row" style={{ display: "block" }}>
        <div style={{ marginBottom: 6 }}>Signed-in devices</div>
        {sessions.length === 0 && <div className="faint">no sessions recorded</div>}
        {sessions.map((s) => (
          <div key={s.id} style={{ display: "flex", alignItems: "center", gap: 8,
                                   marginBottom: 4 }}>
            <span>{s.device}</span>
            <span className="faint" style={{ fontSize: 11 }}>{when(s.created_at)}</span>
            {s.revoked_at ? (
              <span className="dim" style={{ fontSize: 11 }}>signed out</span>
            ) : (
              <button onClick={() => revoke(s)} disabled={busy}>Sign out</button>
            )}
          </div>
        ))}
        <div className="faint" style={{ fontSize: 11, marginTop: 4 }}>
          signing a device out revokes its token on the server — the next request
          from that device fails, whether or not it still holds the string
        </div>
      </div>

      {error && <div className="error" style={{ marginTop: 8 }}>{error}</div>}
    </div>
  );
}
