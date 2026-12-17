"use client";

/**
 * D8's kill switch — both switches, one tap each, always visible. Setting
 * either is immediate; the reason is asked for; releasing is as
 * deliberate as setting (§24.1).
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
  const [confirming, setConfirming] = useState<null | { level: string; scope: number | null; kind: "stop" | "flatten" }>(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async () => {
    try {
      const state = await api.get("/api/kill");
      setSwitches(state.switches ?? []);
    } catch { /* retried on the next interaction */ }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function set(kind: "stop" | "flatten", level: string, scope: number | null) {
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
  }

  async function clear(sw: Switch) {
    await api.post("/api/kill/clear", { level: sw.level, scope_id: sw.scope_id });
    await load();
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
          <button style={{ marginTop: 6, width: "100%" }} onClick={() => clear(sw)}>
            Release {sw.level} switch
          </button>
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
