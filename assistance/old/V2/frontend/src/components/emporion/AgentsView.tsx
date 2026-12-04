"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, fmtNum, fmtTime } from "@/lib/api";
import { EmptyState, SkeletonRows, StatCard } from "./bits";
import { Gauge, Toolbar, confPct, itemsOf } from "./v3/shared";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { AlertTriangle, Bot, Brain, ChevronDown, History, Play, Plug, ShieldAlert, Wrench } from "lucide-react";

/* ------------------------------------------------------------------- types */

interface AgentDef {
  id: string;
  name: string;
  role: string;
  description: string;
}

interface Opinion {
  agent?: string;
  agent_id?: string;
  name?: string;
  stance?: string;
  confidence?: number;
  thesis?: string;
  key_points?: string[];
}

interface Verdict {
  stance: string;
  confidence: number;
  votes: Record<string, number> | string[];
  risk_veto: boolean;
  thesis: string;
}

interface CommitteeResult {
  topic: string;
  rounds: Opinion[][];
  verdict: Verdict;
  agents?: AgentDef[];
}

interface McpTool {
  name: string;
  description: string;
  input_schema: Record<string, unknown> | null;
}

interface Guardrails {
  max_order_size: number;
  max_daily_trades: number;
  symbol_whitelist: string[];
  live_requires_approval: boolean;
}

interface RunRow {
  id?: string;
  topic?: string;
  created_at?: string;
  stance?: string;
  confidence?: number;
  verdict?: { stance?: string; confidence?: number };
}

/* ----------------------------------------------------------------- helpers */

type Tone = "up" | "down" | "neutral";

function stanceTone(stance: string | null | undefined): Tone {
  const s = (stance ?? "").toLowerCase();
  if (["bullish", "long", "buy", "positive", "yes"].some((k) => s.includes(k))) return "up";
  if (["bearish", "short", "sell", "negative", "no"].some((k) => s.includes(k))) return "down";
  return "neutral";
}

const TONE_BORDER: Record<Tone, string> = {
  up: "border-emerald-500/40",
  down: "border-red-500/40",
  neutral: "border-input",
};
const TONE_TEXT: Record<Tone, string> = {
  up: "text-up",
  down: "text-down",
  neutral: "text-foreground/80",
};

function ConfidenceBar({ value }: { value: number | null | undefined }) {
  const v = Math.max(0, Math.min(100, confPct(value)));
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-accent">
        <div
          className={`h-full rounded-full ${v >= 66 ? "bg-emerald-500" : v >= 33 ? "bg-amber-500" : "bg-red-500"}`}
          style={{ width: `${v}%` }}
        />
      </div>
      <span className="w-9 shrink-0 text-right font-mono text-[10px] text-muted-foreground">{fmtNum(v, 0)}%</span>
    </div>
  );
}

function OpinionCard({ opinion }: { opinion: Opinion }) {
  const tone = stanceTone(opinion.stance);
  const name = opinion.agent ?? opinion.name ?? opinion.agent_id ?? "agent";
  const points = Array.isArray(opinion.key_points) ? opinion.key_points : [];
  return (
    <div className={`rounded-xl border bg-card/60 p-4 ${TONE_BORDER[tone]}`}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
          <Bot className="h-3.5 w-3.5 text-warn" /> {name}
        </span>
        <span className={`text-xs font-bold uppercase tracking-wider ${TONE_TEXT[tone]}`}>
          {opinion.stance ?? "neutral"}
        </span>
      </div>
      <div className="mb-2">
        <ConfidenceBar value={opinion.confidence} />
      </div>
      {opinion.thesis && <p className="mb-2 text-xs leading-relaxed text-muted-foreground">{opinion.thesis}</p>}
      {points.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {points.slice(0, 4).map((p, i) => (
            <span key={i} className="rounded border border-input bg-background px-1.5 py-0.5 text-[10px] text-muted-foreground">
              {p}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

const MCP_SNIPPET = `{
  "mcpServers": {
    "emporion-chronos": {
      "url": "http://localhost:8000/api/v1/ai/mcp"
    }
  }
}`;

/* ------------------------------------------------------------------- view */

export function AgentsView() {
  const [agents, setAgents] = useState<AgentDef[] | null>(null);
  const [tools, setTools] = useState<McpTool[] | null>(null);
  const [guard, setGuard] = useState<Guardrails | null>(null);
  const [runs, setRuns] = useState<RunRow[] | null>(null);

  const [topic, setTopic] = useState("");
  const [symbol, setSymbol] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<CommitteeResult | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const [a, m, g, r] = await Promise.all([
        api.get<{ agents?: AgentDef[] } | AgentDef[]>("api/v1/ai/agents"),
        api.get<{ tools?: McpTool[] }>("api/v1/ai/mcp"),
        api.get<Guardrails>("api/v1/ai/guardrails"),
        api.get<RunRow[] | { items?: RunRow[] }>("api/v1/ai/runs"),
      ]);
      if (!alive) return;
      if (a.ok) {
        const list = Array.isArray(a.data) ? a.data : (a.data.agents ?? []);
        setAgents(list);
      } else setAgents([]);
      if (m.ok) setTools(Array.isArray(m.data.tools) ? m.data.tools : []);
      else setTools([]);
      if (g.ok) {
        // router wraps the payload: {ok, guardrails, source} — with the
        // contract shape (flat) as fallback
        const raw = g.data as { guardrails?: Guardrails } & Guardrails;
        setGuard(raw.guardrails ?? raw);
      }
      if (r.ok) setRuns(itemsOf(r.data, "runs"));
      else setRuns([]);
    })();
    return () => {
      alive = false;
    };
  }, []);

  const runCommittee = async () => {
    if (!topic.trim()) {
      toast.error("Give the committee a topic");
      return;
    }
    setRunning(true);
    setResult(null);
    const res = await api.post<CommitteeResult>("api/v1/ai/committee/run", {
      topic: topic.trim(),
      ...(symbol.trim() ? { context: { symbol: symbol.trim().toUpperCase() } } : {}),
    });
    setRunning(false);
    if (res.ok) {
      setResult(res.data);
      toast.success("Committee verdict ready");
      // refresh history
      api.get<RunRow[] | { [k: string]: unknown }>("api/v1/ai/runs").then((r) => {
        if (r.ok) setRuns(itemsOf(r.data, "runs"));
      });
    } else if (res.status === 404) {
      toast.error("AI engine warming up — committee not mounted yet");
    } else {
      toast.error("Committee run failed");
    }
  };

  const votesEntries: Array<[string, number]> = (() => {
    const v = result?.verdict?.votes;
    if (!v) return [];
    if (Array.isArray(v)) {
      const counts: Record<string, number> = {};
      v.forEach((s) => {
        const key = s ?? "neutral";
        counts[key] = (counts[key] ?? 0) + 1;
      });
      return Object.entries(counts);
    }
    return Object.entries(v).map(([k, n]) => [k, Number(n)]);
  })();

  const verdictTone = stanceTone(result?.verdict?.stance);

  return (
    <div className="space-y-6">
      <Toolbar
        title="AI Agents"
        subtitle="Committee debates, agent registry, MCP tool manifest and guardrails."
      />

      {/* guardrails summary */}
      {guard === null ? (
        <SkeletonRows rows={2} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Max Order Size" value={fmtNum(guard.max_order_size, 2)} sub="lots per order" icon={<ShieldAlert className="h-4 w-4" />} />
          <StatCard label="Max Daily Trades" value={fmtNum(guard.max_daily_trades, 0)} sub="across all engines" />
          <StatCard
            label="Symbol Whitelist"
            value={guard.symbol_whitelist?.length ? `${guard.symbol_whitelist.length} symbols` : "Any symbol"}
            sub={guard.symbol_whitelist?.length ? guard.symbol_whitelist.slice(0, 4).join(", ") : "unrestricted"}
          />
          <StatCard
            label="Live Approval"
            value={guard.live_requires_approval ? "Required" : "Not required"}
            tone={guard.live_requires_approval ? "neutral" : "down"}
            sub="human sign-off for live trades"
          />
        </div>
      )}

      {/* committee runner */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Brain className="h-4 w-4 text-warn" /> Committee Runner
        </h3>
        <p className="mb-4 text-xs text-muted-foreground">
          Put a question to the full agent committee — analysts debate in rounds, then a verdict is
          synthesized.
        </p>
        <div className="grid gap-4 sm:grid-cols-[1fr_180px_auto]">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Topic</Label>
            <Input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Should we long gold into the FOMC minutes?"
              className="border-border bg-background text-sm"
              onKeyDown={(e) => e.key === "Enter" && runCommittee()}
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Symbol (optional)</Label>
            <Input
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              placeholder="XAUUSD"
              className="border-border bg-background font-mono text-sm uppercase"
            />
          </div>
          <div className="flex items-end">
            <Button
              onClick={runCommittee}
              disabled={running}
              className="bg-amber-500 text-zinc-950 hover:bg-primary"
            >
              <Play className="mr-2 h-4 w-4" /> {running ? "In session…" : "Run committee"}
            </Button>
          </div>
        </div>

        {running && (
          <div className="mt-4 flex items-center gap-3 rounded-lg border border-amber-500/20 bg-amber-500/5 px-4 py-3">
            <span className="h-2 w-2 animate-pulse rounded-full bg-primary" />
            <span className="text-sm text-amber-200/80">
              Committee in session — agents are exchanging opinions…
            </span>
          </div>
        )}

        {result && (
          <div className="mt-5 space-y-4">
            {/* verdict banner */}
            <div
              className={`rounded-xl border p-5 ${TONE_BORDER[verdictTone]} bg-background`}
            >
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-widest text-muted-foreground">
                    Verdict — {result.topic}
                  </div>
                  <div className={`mt-1 text-2xl font-bold uppercase tracking-wide ${TONE_TEXT[verdictTone]}`}>
                    {result.verdict.stance}
                  </div>
                  {result.verdict.thesis && (
                    <p className="mt-2 max-w-xl text-xs leading-relaxed text-muted-foreground">
                      {result.verdict.thesis}
                    </p>
                  )}
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    {votesEntries.map(([k, n]) => (
                      <Badge key={k} variant="outline" className="border-input font-mono text-xs text-foreground/80">
                        {k}: {n}
                      </Badge>
                    ))}
                  </div>
                  {result.verdict.risk_veto && (
                    <div className="mt-3 flex items-center gap-2 rounded-lg border border-red-500/40 bg-down-soft px-3 py-2 text-xs font-medium text-red-300">
                      <AlertTriangle className="h-4 w-4" />
                      Risk officer veto — live execution blocked for this proposal
                    </div>
                  )}
                </div>
                <Gauge
                  value={confPct(result.verdict.confidence)}
                  label="confidence"
                  tone={verdictTone === "up" ? "emerald" : verdictTone === "down" ? "red" : "amber"}
                />
              </div>
            </div>

            {/* rounds */}
            {(result.rounds ?? []).map((round, i) => (
              <div key={i}>
                <div className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground">
                  Round {i + 1}
                </div>
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {round.map((o, j) => (
                    <OpinionCard key={j} opinion={o} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* agents grid */}
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
            <Bot className="h-4 w-4 text-warn" /> Agent Registry
          </h3>
          {agents === null ? (
            <SkeletonRows rows={3} />
          ) : agents.length === 0 ? (
            <EmptyState title="No agents registered" hint="The AI engine exposes agents once mounted" />
          ) : (
            <div className="space-y-3">
              {agents.map((a) => (
                <div key={a.id ?? a.name} className="rounded-lg border border-border bg-background p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold capitalize text-foreground">{a.name}</span>
                    <span className="rounded border border-warn/30 bg-warn-soft px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-warn">
                      {a.role}
                    </span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{a.description ?? a.role}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* MCP tools */}
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
            <Plug className="h-4 w-4 text-warn" /> MCP Tools
          </h3>
          <p className="mb-3 text-xs text-muted-foreground">
            Model Context Protocol manifest — connect Claude, Cursor or any MCP client.
          </p>
          <div className="mb-3 rounded-lg border border-border bg-background p-3">
            <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground">
              Connect
            </div>
            <pre className="overflow-x-auto font-mono text-[11px] leading-relaxed text-muted-foreground">{MCP_SNIPPET}</pre>
            <p className="mt-1.5 text-[10px] text-muted-foreground/60">
              Claude Desktop → claude_desktop_config.json · Cursor → MCP settings · inside Docker use
              http://backend:8000/api/v1/ai/mcp
            </p>
          </div>
          {tools === null ? (
            <SkeletonRows rows={3} />
          ) : tools.length === 0 ? (
            <EmptyState title="No tools exposed yet" hint="The MCP manifest appears once the AI engine is mounted" />
          ) : (
            <div className="space-y-2">
              {tools.map((t) => (
                <Collapsible key={t.name}>
                  <div className="rounded-lg border border-border bg-background">
                    <CollapsibleTrigger className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left">
                      <span className="flex items-center gap-2 font-mono text-xs text-foreground/90">
                        <Wrench className="h-3.5 w-3.5 text-warn" /> {t.name}
                      </span>
                      <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                    </CollapsibleTrigger>
                    <div className="px-3 pb-2 text-xs text-muted-foreground">{t.description}</div>
                    <CollapsibleContent>
                      <pre className="mx-3 mb-3 max-h-48 overflow-auto rounded border border-border bg-black/40 p-2 font-mono text-[10px] leading-relaxed text-muted-foreground">
                        {JSON.stringify(t.input_schema ?? {}, null, 2)}
                      </pre>
                    </CollapsibleContent>
                  </div>
                </Collapsible>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* run history */}
      <div className="rounded-xl border border-border bg-card/60 p-5">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <History className="h-4 w-4 text-warn" /> Committee History
        </h3>
        {runs === null ? (
          <SkeletonRows rows={3} />
        ) : runs.length === 0 ? (
          <EmptyState title="No committee runs yet" hint="Run your first debate above" />
        ) : (
          <div className="space-y-2">
            {runs.slice(0, 10).map((r, i) => {
              const stance = r.verdict?.stance ?? r.stance ?? "—";
              const conf = r.verdict?.confidence ?? r.confidence;
              const tone = stanceTone(stance);
              return (
                <div
                  key={r.id ?? i}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border bg-background px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm text-foreground/90">{r.topic ?? "—"}</div>
                    <div className="text-[10px] text-muted-foreground/60">
                      {r.created_at ? fmtTime(r.created_at) : ""}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    {conf != null && <span className="font-mono text-xs text-muted-foreground">{fmtNum(confPct(conf), 0)}%</span>}
                    <span className={`text-xs font-bold uppercase ${TONE_TEXT[tone]}`}>{stance}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
