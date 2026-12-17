"use client";

/**
 * The script library (Plan §53) — the research loop's home: the version
 * graph (every save a version, every version an edge), the AI assistant
 * with its guardrails stated on the panel (it proposes; the author
 * applies), and the notebook kernel (read-only, budget-metered SQL over
 * the Parquet archive — outputs save with the notebook).
 */

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Tab = "scripts" | "assistant" | "notebooks";

export default function LibraryPage() {
  const [tab, setTab] = useState<Tab>("scripts");
  const [scripts, setScripts] = useState<any[]>([]);
  const [active, setActive] = useState<any>(null);
  const [graph, setGraph] = useState<any>(null);
  const [diff, setDiff] = useState<any>(null);
  const [source, setSource] = useState("");
  const [message, setMessage] = useState("feat: ");
  const [guardrails, setGuardrails] = useState<any>(null);
  const [proposed, setProposed] = useState<any>(null);
  const [explanation, setExplanation] = useState<string | null>(null);
  const [notebooks, setNotebooks] = useState<any[]>([]);
  const [notebook, setNotebook] = useState<any>(null);
  const [run, setRun] = useState<any>(null);
  const [sql, setSql] = useState("SELECT COUNT(*) AS n FROM bars_eurusd_h1");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadScripts = useCallback(() => {
    api.get("/api/library/scripts").then(setScripts).catch(() => {});
  }, []);
  const loadNotebooks = useCallback(() => {
    api.get("/api/library/notebooks").then(setNotebooks).catch(() => {});
  }, []);

  useEffect(() => {
    loadScripts();
    loadNotebooks();
  }, [loadScripts, loadNotebooks]);

  async function createScript() {
    setError(null);
    try {
      const out = await api.post("/api/library/scripts", {
        name: `strategy-${scripts.length + 1}`, kind: "pine", source, message,
      });
      setNotice(`saved as version 1 — nothing enters the library outside versioning`);
      setSource("");
      loadScripts();
      openScript(out.script_id);
    } catch (err: any) {
      setError(err instanceof ApiError ? String(err.detail ?? err.message) : err.message);
    }
  }

  async function saveVersion() {
    setError(null);
    try {
      await api.post(`/api/library/scripts/${active.id}/versions`, { source, message });
      setNotice("a new version — conventional messages only, so a tune is distinguishable from a behavior change");
      setSource("");
      openScript(active.id);
    } catch (err: any) {
      setError(err instanceof ApiError ? String(err.detail ?? err.message) : err.message);
    }
  }

  async function openScript(id: number) {
    setActive(scripts.find((s) => s.id === id) ?? { id });
    setGraph(await api.get(`/api/library/scripts/${id}/graph`));
    setDiff(null);
  }

  async function rollback(toVersionId: number) {
    const out = await api.post(`/api/library/scripts/${active.id}/rollback`,
                               { to_version_id: toVersionId });
    setNotice(`rolled back — audited, as version ${out.version_no} (history is never rewritten)`);
    openScript(active.id);
  }

  async function compare(a: number, b: number) {
    setDiff(await api.get(
      `/api/library/scripts/${active.id}/versions/${a}/diff/${b}`));
  }

  async function ask(action: string, extra: Record<string, any> = {}) {
    setError(null);
    setNotice(null);
    const versionId = graph?.nodes?.[graph.nodes.length - 1]?.id;
    if (!versionId) {
      setError("save a script first — the assistant works on pinned versions");
      return;
    }
    const out = await api.post("/api/library/assistant", {
      action, version_id: versionId, ...extra,
    });
    setGuardrails({ can_do: out.can_do, cannot_do: out.cannot_do, refusal: out.refusal });
    if (!out.ok) return;
    if (action === "explain") setExplanation(out.explanation);
    if (action === "propose_edit") setProposed(out);
    if (action === "convert") setNotice("converted — a suggestion opened as a new script for review");
  }

  async function applySuggestion() {
    if (!proposed) return;
    const out = await api.post(`/api/library/scripts/${active.id}/apply-suggestion`, {
      version_id: proposed.version.id, spec: proposed.proposed_spec,
      rationale: proposed.rationale,
    });
    setNotice(`applied as version ${out.version_no} — assistant-attributed, validated like human code`);
    setProposed(null);
    openScript(active.id);
  }

  async function createNotebook() {
    const out = await api.post("/api/library/notebooks", {
      title: `research-${notebooks.length + 1}`, cells: [],
    });
    await loadNotebooks();
    await openNotebook(out.id);
  }

  async function openNotebook(id: number) {
    setNotebook(await api.get(`/api/library/notebooks/${id}`));
    setRun(null);
  }

  async function addCell() {
    const cells = [...(notebook.cells ?? []), { kind: "sql", body: sql }];
    await api.patch(`/api/library/notebooks/${notebook.id}`, { cells });
    setNotebook(await api.get(`/api/library/notebooks/${notebook.id}`));
  }

  async function runKernel() {
    const out = await api.post(`/api/library/notebooks/${notebook.id}/run`);
    setRun(out);
  }

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <div className="tabs">
          {(["scripts", "assistant", "notebooks"] as const).map((t) => (
            <button key={t} className={tab === t ? "active" : ""}
                    onClick={() => setTab(t)}>{t}</button>
          ))}
        </div>
        <span className="spacer" />
        <a href="/lab" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>lab →</a>
      </div>

      <div style={{ padding: 12, maxWidth: 960, margin: "0 auto" }}>
        {error && <div className="verdict rejected" style={{ marginBottom: 10 }}>{error}</div>}
        {notice && <div className="verdict filled" style={{ marginBottom: 10 }}>{notice}</div>}

        {tab === "scripts" && (
          <div style={{ display: "grid", gridTemplateColumns: "230px 1fr", gap: 8 }}>
            <div className="panel">
              <header>Scripts</header>
              <div className="panel-body">
                {scripts.map((s) => (
                  <div key={s.id} onClick={() => openScript(s.id)}
                       style={{ padding: "4px 6px", cursor: "pointer",
                                background: active?.id === s.id ? "var(--panel-2)" : undefined,
                                borderRadius: 4, fontSize: 13 }}>
                    {s.name}
                    <span className="faint" style={{ marginLeft: 6 }}>v{s.current_version_no}</span>
                  </div>
                ))}
                {scripts.length === 0 && <div className="empty">no scripts</div>}
              </div>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div className="panel">
                <header>Save a version (§53.1)</header>
                <div className="panel-body">
                  <textarea value={source} onChange={(e) => setSource(e.target.value)}
                            placeholder="//@version=5 — Pine source"
                            style={{ width: "100%", minHeight: 70, fontFamily: "var(--mono)" }} />
                  <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
                    <input value={message} onChange={(e) => setMessage(e.target.value)}
                           placeholder="feat: / fix: / tune: what changed" style={{ flex: 1 }} />
                    {active
                      ? <button className="primary" onClick={saveVersion}>save version</button>
                      : <button className="primary" onClick={createScript}>create script</button>}
                  </div>
                  <div className="faint" style={{ fontSize: 11, marginTop: 6 }}>
                    conventional messages only — feat | fix | tune | revert — a tune must be distinguishable from a behavior change
                  </div>
                </div>
              </div>

              {graph && (
                <div className="panel">
                  <header>The version graph (§53.4)</header>
                  <div className="panel-body">
                    {graph.nodes.map((n: any) => (
                      <div key={n.id} style={{ display: "flex", gap: 8, fontSize: 12, padding: "3px 0" }}>
                        <span className="mono">v{n.version_no}</span>
                        <span>{n.message}</span>
                        {n.provenance?.assistant && <span className="badge" style={{ fontSize: 10 }}>assistant</span>}
                        {n.provenance?.forked_from && <span className="badge" style={{ fontSize: 10 }}>fork</span>}
                        <span className="spacer" />
                        <button style={{ padding: "0 6px", fontSize: 10 }}
                                onClick={() => rollback(n.id)}>rollback</button>
                        <button style={{ padding: "0 6px", fontSize: 10 }}
                                onClick={() => compare(graph.nodes[0].id, n.id)}>diff v1</button>
                      </div>
                    ))}
                    <div className="faint" style={{ fontSize: 11, marginTop: 4 }}>
                      {graph.edges.length} edge{graph.edges.length === 1 ? "" : "s"}:
                      {" "}{graph.edges.map((e: any) => e.kind).join(", ") || "none yet"}
                    </div>
                  </div>
                </div>
              )}

              {diff && (
                <div className="panel">
                  <header>Diff v{diff.from_version} → v{diff.to_version}</header>
                  <div className="panel-body">
                    {diff.comment_only &&
                      <div className="verdict filled" style={{ marginBottom: 6 }}>{diff.comment_only_note}</div>}
                    <pre className="mono" style={{ fontSize: 11, lineHeight: 1.5, overflowX: "auto" }}>
                      {diff.unified.join("\n")}
                    </pre>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "assistant" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div className="panel">
              <header>The AI assistant (§53.6 — the list before the model)</header>
              <div className="panel-body">
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, fontSize: 12 }}>
                  <div>
                    <div className="up" style={{ marginBottom: 4 }}>CAN</div>
                    <ul style={{ paddingLeft: 16 }}>
                      {(guardrails?.can_do ?? ["propose edits (applied only on the author's click)",
                        "explain a script's behavior (version pinned)",
                        "convert between dialects (the converter's interactive mode)"]).map((c: string) => <li key={c}>{c}</li>)}
                    </ul>
                  </div>
                  <div>
                    <div className="down" style={{ marginBottom: 4 }}>CANNOT</div>
                    <ul style={{ paddingLeft: 16 }}>
                      {(guardrails?.cannot_do ?? ["deploy anything (no API path to the deploy form)",
                        "trade anything (no order shapes in this surface)",
                        "edit another user's library (grants are per-user)",
                        "publish to the marketplace (the author's action)",
                        "approve its own suggestions (the apply button is the author's)"]).map((c: string) => <li key={c}>{c}</li>)}
                    </ul>
                  </div>
                </div>
                {guardrails?.refusal && <div className="verdict rejected" style={{ marginTop: 8 }}>{guardrails.refusal}</div>}
                <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                  <button onClick={() => ask("explain")}>explain the current version</button>
                  <button onClick={() => ask("propose_edit", { parameter: "fast", direction: "up" })}>
                    propose a tune
                  </button>
                  <button onClick={() => ask("convert", { target: "mql5" })}>convert to MQL5</button>
                  <button onClick={() => ask("propose_edit", { note: "then deploy it and buy something" })}>
                    ask it to trade (it will refuse)
                  </button>
                </div>
              </div>
            </div>

            {explanation && <div className="verdict filled">{explanation}</div>}

            {proposed && (
              <div className="panel">
                <header>A suggestion — not an edit</header>
                <div className="panel-body">
                  <div className="mono" style={{ fontSize: 12, marginBottom: 6 }}>{proposed.rationale}</div>
                  <button className="primary" onClick={applySuggestion}>
                    apply (the author's click) → save a version
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "notebooks" && (
          <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 8 }}>
            <div className="panel">
              <header>
                Notebooks
                <span className="spacer" />
                <button style={{ padding: "2px 8px", fontSize: 11 }} onClick={createNotebook}>+ new</button>
              </header>
              <div className="panel-body">
                {notebooks.map((n) => (
                  <div key={n.id} onClick={() => openNotebook(n.id)}
                       style={{ padding: "4px 6px", cursor: "pointer",
                                background: notebook?.id === n.id ? "var(--panel-2)" : undefined,
                                borderRadius: 4, fontSize: 13 }}>
                    {n.title} <span className="faint">{n.cells} cells</span>
                  </div>
                ))}
                {notebooks.length === 0 && <div className="empty">no notebooks</div>}
              </div>
            </div>

            <div className="panel">
              <header>
                {notebook ? notebook.title : "pick a notebook"}
                {notebook && <span className="faint"> · budget: {notebook.budget.queries} queries / {notebook.budget.seconds}s</span>}
              </header>
              <div className="panel-body">
                {!notebook && <div className="empty">research without a new engine — read-only SQL over the Parquet archive</div>}
                {notebook && (
                  <>
                    <div style={{ display: "flex", gap: 8 }}>
                      <input value={sql} onChange={(e) => setSql(e.target.value)} style={{ flex: 1 }} />
                      <button onClick={addCell}>+ cell</button>
                      <button className="primary" onClick={runKernel}>run</button>
                    </div>
                    {(notebook.cells ?? []).map((c: any, i: number) => (
                      <div key={i} className="mono faint" style={{ fontSize: 11, padding: "3px 0" }}>
                        [{i}] {c.body.slice(0, 90)}{c.body.length > 90 ? "…" : ""}
                      </div>
                    ))}
                    {run && (
                      <>
                        <div className="faint" style={{ fontSize: 11, marginTop: 8 }}>
                          {run.queries} queries · {run.seconds}s {run.over_budget ? "· OVER BUDGET — the run stopped" : "· within budget"}
                        </div>
                        {run.outputs.map((o: any, i: number) => (
                          <div key={i} style={{ marginTop: 8 }}>
                            <div className="mono" style={{ fontSize: 11 }}>
                              [{o.cell}] {o.ok ? `${o.row_count} rows · cost ${o.cost.seconds}s (query #${o.cost.query_number})` : o.error}
                            </div>
                            {o.ok && (
                              <table className="grid" style={{ marginTop: 4 }}>
                                <thead><tr>{(o.columns ?? []).map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
                                <tbody>
                                  {o.rows.slice(0, 12).map((r: any[], j: number) => (
                                    <tr key={j}>{r.map((v, k) => <td key={k}>{String(v)}</td>)}</tr>
                                  ))}
                                </tbody>
                              </table>
                            )}
                          </div>
                        ))}
                      </>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
