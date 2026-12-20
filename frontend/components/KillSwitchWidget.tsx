"use client";

/**
 * D8's kill switch — both switches, one tap each, always visible. Setting
 * either is immediate; the reason is asked for; releasing is as
 * deliberate as setting (§24.1).
 *
 * The two scopes are not equal. An **account** switch is the account owner's
 * (this panel's buttons). A **platform** switch halts every user, so setting
 * or releasing it is an operator action (§23.5) — a non-operator sees the
 * switch (it is affecting them) but cannot release it, and is told why
 * rather than meeting a bare 403.
 */

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

type Switch = {
  id: number; level: string; scope_id: number | null;
  stop_intents: boolean; flatten: boolean; reason: string | null;
};

export default function KillSwitchWidget({ accountId, onChanged }: {
  accountId: number | null; onChanged?: () => void;
}) {
  const [switches, setSwitches] = useState<Switch[]>([]);
  const [isOperator, setIsOperator] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<null | { level: string; scope: number | null; kind: "stop" | "flatten" }>(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async () => {
    try {
      const state = await api.get("/api/kill");
      setSwitches(state.switches ?? []);
    } catch { /* retried on the next interaction */ }
  }, []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    // the operator flag decides whether the platform row is actionable
    api.get("/api/auth/me")
      .then((me) => setIsOperator(Boolean(me?.is_operator)))
      .catch(() => setIsOperator(false));
  }, []);

  async function set(kind: "stop" | "flatten", level: string, scope: number | null) {
    setError(null);
    try {
      await api.post("/api/kill", {
        level, scope_id: scope,
        stop_intents: kind === "stop",
        flatten: kind === "flatten",
        reason: reason || (kind === "stop" ? "manual stop from the terminal" : "manual flatten from the terminal"),
      });
      setConfirming(null);
      setReason("");
      await load();
      onChanged?.();
    } catch (err: any) {
      // §48.9: a refusal names its rail and its remedy — never a bare code
      const r = err?.rejection;
      setError(r ? `${r.reason}${r.remedy ? ` — ${r.remedy}` : ""}` : String(err?.message ?? err));
      setConfirming(null);
    }
  }

  async function clear(sw: Switch) {
    setError(null);
    try {
      await api.post("/api/kill/clear", { level: sw.level, scope_id: sw.scope_id });
      await load();
      onChanged?.();
    } catch (err: any) {
      const r = err?.rejection;
      setError(r ? `${r.reason}${r.remedy ? ` — ${r.remedy}` : ""}` : String(err?.message ?? err));
    }
  }

  const active = switches.filter((s) => s.stop_intents || s.flatten);

  return (
    <div className="kill">
      {active.map((sw) => (
        <div key={sw.id} className="state">
          ⏸ {sw.level.toUpperCase()} kill active
          {sw.stop_intents && <span> · new intents stopped</span>}
          {sw.flatten && <span> · flattening</span>}
          {sw.reason && <div className="dim">“{sw.reason}”</div>}
          {sw.level === "platform" && !isOperator ? (
            <div className="faint" style={{ marginTop: 6, fontSize: 11 }}>
              set by an operator — releasing it is an operator action
            </div>
          ) : (
            <button style={{ marginTop: 6, width: "100%" }} onClick={() => clear(sw)}>
              Release {sw.level} switch
            </button>
          )}
        </div>
      ))}

      {!active.length && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
          <button className="danger" disabled={accountId == null}
                  onClick={() => setConfirming({ level: "account", scope: accountId, kind: "stop" })}>
            Stop intents
          </button>
          <button className="danger" disabled={accountId == null}
                  onClick={() => setConfirming({ level: "account", scope: accountId, kind: "flatten" })}>
            Flatten all
          </button>
        </div>
      )}

      {error && <div className="error" style={{ marginTop: 6 }}>{error}</div>}

      {confirming && (
        <div className="card" style={{ margin: 0, padding: 10 }}>
          <div style={{ marginBottom: 8 }}>
            {confirming.kind === "stop"
              ? "Stop all new intents on this account? Exits still pass; the rails reject entries."
              : "Close every open position on this account NOW through the same rails?"}
          </div>
          <input placeholder="why? (recorded)" value={reason}
                 onChange={(e) => setReason(e.target.value)} />
          <div style={{ display: "flex", gap: 6, marginTop: 8 }}>
            <button className={confirming.kind === "stop" ? "" : "danger"} style={{ flex: 1 }}
                    onClick={() => set(confirming.kind, confirming.level, confirming.scope)}>
              Confirm
            </button>
            <button style={{ flex: 1 }} onClick={() => setConfirming(null)}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
