"use client";

/**
 * Competitions and prop-firm-sim challenges (Plan §54.2–54.4, §37.5) —
 * the practice community: weekly competitions whose rulesets ARE the
 * entrants' rails, and simulated funded challenges with gauges computed
 * from fills, labeled simulated, verdicts at the profile's own criteria.
 */

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Tab = "competitions" | "challenges";

export default function CompetitionsPage() {
  const [tab, setTab] = useState<Tab>("competitions");
  const [competitions, setCompetitions] = useState<any[]>([]);
  const [standings, setStandings] = useState<Record<number, any>>({});
  const [profiles, setProfiles] = useState<any[]>([]);
  const [challenges, setChallenges] = useState<any[]>([]);
  const [name, setName] = useState("weekly");
  const [days, setDays] = useState("7");
  const [balance, setBalance] = useState("10000");
  const [dailyLoss, setDailyLoss] = useState("5");
  const [maxDd, setMaxDd] = useState("8");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const comps = await api.get("/api/practice/competitions");
      setCompetitions(comps);
      const st: Record<number, any> = {};
      for (const c of comps) {
        st[c.id] = await api.get(`/api/practice/competitions/${c.id}/standings`);
      }
      setStandings(st);
    } catch { /* retried on the next action */ }
  }, []);

  const loadChallenges = useCallback(async () => {
    try {
      setProfiles(await api.get("/api/practice/profiles"));
      setChallenges(await api.get("/api/practice/challenges"));
    } catch { /* retried on the next action */ }
  }, []);

  useEffect(() => {
    load();
    loadChallenges();
  }, [load, loadChallenges]);

  async function create() {
    setError(null);
    try {
      const ends = new Date(Date.now() + Number(days) * 86_400_000).toISOString();
      await api.post("/api/practice/competitions", {
        name, ends_at: ends,
        ruleset: { starting_balance: parseFloat(balance),
                   daily_loss_pct: parseFloat(dailyLoss),
                   max_drawdown_pct: parseFloat(maxDd) },
      });
      setNotice(`created ${name} — rules enforced by the rails, tie-break displayed on entry`);
      await load();
    } catch (err: any) {
      const detail = err instanceof ApiError ? err.detail?.detail : err.message;
      setError(detail?.errors?.join("; ") ?? String(detail ?? err.message));
    }
  }

  async function enter(id: number) {
    setError(null);
    try {
      await api.post(`/api/practice/competitions/${id}/enter`);
      await load();
    } catch (err: any) {
      setError(err instanceof ApiError ? String(err.detail?.detail ?? err.message) : String(err));
    }
  }

  async function close(id: number) {
    setError(null);
    try {
      const out = await api.post(`/api/practice/competitions/${id}/close`);
      setNotice(`frozen — winner certified paper-marked (${out.winner_certificates?.[0]?.truth_label})`);
      await load();
    } catch (err: any) {
      setError(err instanceof ApiError ? String(err.detail?.detail ?? err.message) : String(err));
    }
  }

  async function startChallenge(profileId: number) {
    setError(null);
    try {
      await api.post("/api/practice/challenges", { profile_id: profileId });
      await loadChallenges();
    } catch (err: any) {
      setError(String(err.message));
    }
  }

  async function evaluate(id: number) {
    setError(null);
    try {
      const out = await api.post(`/api/practice/challenges/${id}/evaluate`);
      setNotice(`${out.state}: ${out.reason ?? "—"}`);
      await loadChallenges();
    } catch (err: any) {
      setError(String(err.message));
    }
  }

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <div className="tabs">
          <button className={tab === "competitions" ? "active" : ""}
                  onClick={() => setTab("competitions")}>competitions</button>
          <button className={tab === "challenges" ? "active" : ""}
                  onClick={() => setTab("challenges")}>prop-firm sim</button>
        </div>
        <span className="spacer" />
        <a href="/" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>← terminal</a>
      </div>

      <div style={{ padding: 12, maxWidth: 900, margin: "0 auto" }}>
        {notice && <div className="verdict filled" style={{ marginBottom: 10 }}>{notice}</div>}
        {error && <div className="verdict rejected" style={{ marginBottom: 10 }}>{error}</div>}

        {tab === "competitions" && (
          <>
            <div className="panel" style={{ marginBottom: 12 }}>
              <header>Create a weekly competition (§54.3)</header>
              <div className="panel-body" style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 8 }}>
                <div className="field"><label>Name</label>
                  <input value={name} onChange={(e) => setName(e.target.value)} /></div>
                <div className="field"><label>Days</label>
                  <input value={days} onChange={(e) => setDays(e.target.value)} /></div>
                <div className="field"><label>Balance</label>
                  <input value={balance} onChange={(e) => setBalance(e.target.value)} /></div>
                <div className="field"><label>Daily loss %</label>
                  <input value={dailyLoss} onChange={(e) => setDailyLoss(e.target.value)} /></div>
                <div className="field"><label>Max DD %</label>
                  <input value={maxDd} onChange={(e) => setMaxDd(e.target.value)} /></div>
              </div>
              <div style={{ padding: "0 10px 10px" }}>
                <button className="primary" onClick={create}>create — rules validated at creation</button>
                <span className="faint" style={{ marginLeft: 10 }}>
                  unverifiable rules are rejected, never quietly kept
                </span>
              </div>
            </div>

            {competitions.length === 0 && <div className="empty">no competitions yet</div>}
            {competitions.map((c) => (
              <div key={c.id} className="panel" style={{ marginBottom: 12 }}>
                <header>
                  {c.name}
                  <span className={`badge ${c.state === "open" ? "env-paper" : "env-demo"}`}>{c.state}</span>
                  <span className="faint"> {c.entrants} entrant{c.entrants === 1 ? "" : "s"} · tie-break: {c.tie_break}</span>
                </header>
                <div className="panel-body">
                  <table className="grid">
                    <thead><tr><th>#</th><th>Equity</th><th>Max DD %</th><th>Final trade</th></tr></thead>
                    <tbody>
                      {(standings[c.id]?.standings ?? []).map((s: any, i: number) => (
                        <tr key={s.entry_id}>
                          <td>{i + 1}</td>
                          <td className={s.equity >= c.ruleset.starting_balance ? "up" : "down"}>
                            {s.equity.toLocaleString()}
                          </td>
                          <td>{s.max_drawdown_pct.toFixed(2)}</td>
                          <td className="faint">{s.final_trade_ts?.slice(11, 19) ?? "—"}</td>
                        </tr>
                      ))}
                      {(standings[c.id]?.standings ?? []).length === 0 && (
                        <tr><td colSpan={4} className="empty">no entrants yet</td></tr>
                      )}
                    </tbody>
                  </table>
                  <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                    {c.state === "open" && <button onClick={() => enter(c.id)}>enter</button>}
                    {c.state === "open" && <button className="danger" onClick={() => close(c.id)}>close & freeze</button>}
                  </div>
                </div>
              </div>
            ))}
          </>
        )}

        {tab === "challenges" && (
          <>
            <div className="panel" style={{ marginBottom: 12 }}>
              <header>Firm profiles (the rule library, §54.4)</header>
              <div className="panel-body">
                {profiles.map((p) => (
                  <div key={p.id} style={{ display: "flex", gap: 10, alignItems: "center", padding: "4px 0" }}>
                    <strong>{p.name}</strong>
                    <span className="dim mono" style={{ fontSize: 12 }}>
                      {p.rules.profit_target_pct}% target · {p.rules.daily_loss_pct}% daily ·
                      {" "}{p.rules.max_drawdown_pct}% DD · {p.rules.min_days}d
                      {p.rules.consistency_pct ? ` · ${p.rules.consistency_pct}% consistency` : ""}
                    </span>
                    <span className="spacer" />
                    <button onClick={() => startChallenge(p.id)}>start challenge</button>
                  </div>
                ))}
              </div>
            </div>

            {challenges.map((c) => (
              <div key={c.id} className="panel" style={{ marginBottom: 12 }}>
                <header>
                  challenge #{c.id}
                  <span className={`badge ${c.state === "passed" ? "env-paper" : c.state === "failed" ? "env-live" : "env-demo"}`}>
                    {c.state}
                  </span>
                  <span className="faint">{c.verdict_reason ?? ""}</span>
                </header>
                <div className="panel-body">
                  {(c.gauges ?? {}) && Object.keys(c.gauges).length > 0 && (
                    <table className="grid">
                      <tbody>
                        <tr><td>equity</td><td>{c.gauges.equity?.toLocaleString()}</td></tr>
                        <tr><td>profit vs target</td>
                          <td>{c.gauges.profit_pct}% / {c.gauges.target_pct}%</td></tr>
                        <tr><td>drawdown vs limit</td>
                          <td className={c.gauges.max_drawdown_pct >= c.gauges.drawdown_limit_pct ? "error" : ""}>
                            {c.gauges.max_drawdown_pct}% / {c.gauges.drawdown_limit_pct}%
                          </td></tr>
                        <tr><td>days / min</td><td>{c.gauges.days_traded} / {c.gauges.min_days}</td></tr>
                        {c.gauges.consistency_limit_pct > 0 && (
                          <tr><td>consistency used vs limit</td>
                            <td>{c.gauges.consistency_used_pct}% / {c.gauges.consistency_limit_pct}%</td></tr>
                        )}
                      </tbody>
                    </table>
                  )}
                  <div style={{ display: "flex", gap: 8, marginTop: 8, alignItems: "center" }}>
                    <button onClick={() => evaluate(c.id)}>evaluate the verdict</button>
                    <span className="badge" style={{ color: "#b39ddb", borderColor: "#b39dba" }}>
                      gauges simulated — a dry-run, not a claim about the real firm
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </>
  );
}
