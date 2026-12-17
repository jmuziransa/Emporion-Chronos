"use client";

/**
 * The copiers panel (Plan §8.4, §49.6) — the convergence view: per leg,
 * target vs actual vs the engine's book, divergence visible before it
 * halts, and the §49.6 recovery verbs one click away: resync (confirm-
 * gated), rebase, halt, resume.
 */

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function CopiersPage() {
  const [groups, setGroups] = useState<any[]>([]);
  const [states, setStates] = useState<Record<number, any>>({});
  const [notes, setNotes] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const rows = await api.get("/api/copiers/groups");
      setGroups(rows);
      const next: Record<number, any> = {};
      for (const g of rows) next[g.id] = await api.get(`/api/copiers/groups/${g.id}/state`);
      setStates(next);
    } catch { /* retried below */ }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  async function act(leg: any, verb: "resync" | "rebase" | "halt" | "resume") {
    setNotes(null);
    try {
      if (verb === "resync") {
        // §49.12: resync asks by default; the confirm is explicit
        const asked = await api.post(`/api/copiers/groups/${leg.group_id}/legs/${leg.id}/resync`,
                                     { confirm: false });
        if (asked.resync === "ask") {
          const go = window.confirm(
            `Resync leg ${leg.label ?? leg.id}? The follower is forced back to the leader's shape.`);
          if (!go) return;
          await api.post(`/api/copiers/groups/${leg.group_id}/legs/${leg.id}/resync`,
                         { confirm: true });
        }
      } else if (verb === "rebase") {
        await api.post(`/api/copiers/groups/${leg.group_id}/legs/${leg.id}/rebase`);
      } else if (verb === "halt") {
        await api.post(`/api/copiers/groups/${leg.group_id}/legs/${leg.id}/halt`,
                       { reason: "halted from the copiers panel" });
      } else {
        await api.post(`/api/copiers/groups/${leg.group_id}/legs/${leg.id}/resume`);
      }
      setNotes(`${verb} done`);
      load();
    } catch (err: any) {
      setNotes(String(err.message ?? err));
    }
  }

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <span className="dim">copiers</span>
        <span className="spacer" />
        <a href="/" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>← terminal</a>
      </div>

      <div style={{ padding: 12, maxWidth: 900, margin: "0 auto" }}>
        {!groups.length && (
          <div className="empty">no copy groups yet — create one with the API, or run a cycle after you do</div>
        )}
        {notes && <div className="dim" style={{ marginBottom: 8 }}>{notes}</div>}

        {groups.map((g) => {
          const state = states[g.id];
          return (
            <div key={g.id} className="panel" style={{ marginBottom: 12 }}>
              <header>
                {g.name}
                <span className="faint"> group #{g.id} · leader account {g.leader_account_id}</span>
              </header>
              <div className="panel-body">
                {(state?.legs ?? []).map((leg: any) => (
                  <div key={leg.id} style={{ marginBottom: 14 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                      <strong>{leg.label ?? `leg ${leg.id}`}</strong>
                      <span className={`badge ${leg.state === "active" ? "env-paper" : "env-live"}`}>
                        {leg.state}
                      </span>
                      {leg.paused && <span className="badge">paused</span>}
                      {leg.halted_reason && (
                        <span className="badge env-live" title={leg.halted_reason}>halted: {leg.halted_reason}</span>
                      )}
                      <span className="spacer" />
                      <button onClick={() => act(leg, "resync")}>resync</button>
                      <button onClick={() => act(leg, "rebase")}>rebase</button>
                      <button onClick={() => act(leg, "halt")}>halt</button>
                      <button onClick={() => act(leg, "resume")} disabled={leg.state === "active"}>resume</button>
                    </div>

                    {leg.instruments?.length ? (
                      <table className="grid">
                        <thead>
                          <tr><th>Instrument</th><th>Target</th><th>Actual</th><th>Engine book</th><th>Offset</th><th></th></tr>
                        </thead>
                        <tbody>
                          {leg.instruments.map((row: any) => (
                            <tr key={row.instrument}>
                              <td>{row.instrument}</td>
                              <td>{row.target.toFixed(2)}</td>
                              <td className={row.divergent ? "error" : ""}>{row.actual.toFixed(2)}</td>
                              <td className="dim">{row.engine_book.toFixed(2)}</td>
                              <td className="dim">{row.rebase_offset.toFixed(2)}</td>
                              <td>{row.divergent && <span className="badge env-live">divergent</span>}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <div className="empty">no instruments tracked yet — the leader has no positions, or the first cycle has not run</div>
                    )}
                  </div>
                ))}
                <div style={{ display: "flex", gap: 8 }}>
                  <button onClick={async () => {
                    await api.post(`/api/copiers/groups/${g.id}/cycle`);
                    load();
                  }}>run one cycle now</button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </>
  );
}
