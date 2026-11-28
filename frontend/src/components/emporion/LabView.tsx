"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { api, fmtNum, fmtTime } from "@/lib/api";
import { SideTag, SkeletonRows, StatusBadge } from "@/components/emporion/bits";
import { EmptyState, SectionHeader, shortTs } from "@/components/emporion/v3/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { toast } from "sonner";
import {
  Braces,
  Check,
  ClipboardCopy,
  Code2,
  FileCode2,
  FlaskConical,
  Loader2,
  Pause,
  Play,
  Plus,
  Radio,
  Server,
  TestTube2,
  Trash2,
  Upload,
  Webhook,
} from "lucide-react";

/* ------------------------------ types ------------------------------ */
/* Match the lab API contracts exactly. */

type StrategyKind = "builder" | "code" | "webhook" | "external";
type StrategyStatus = "draft" | "active" | "paused";

interface LabStrategy {
  id: string;
  name: string;
  kind: StrategyKind;
  language: string;
  status: StrategyStatus;
  symbol: string;
  timeframe: string;
  last_run_at: string | null;
  created_at: string;
}

interface TestIntent {
  action: string;
  size_pct: number;
  reason: string;
  bar_ts: string;
}

interface TestResponse {
  intents: TestIntent[];
  ok: boolean;
  error?: string;
}

interface LabSignal {
  id: string;
  strategy_id: string;
  source: string;
  symbol: string;
  side: string;
  price: number;
  size: number;
  status: string;
  created_at: string;
}

interface LabRunner {
  id: string;
  name: string;
  endpoint_url: string;
  status: string;
  last_seen: string | null;
}

interface ImportResponse {
  ok: boolean;
  config: Record<string, unknown> | null;
  needs_review: boolean;
  findings: string[];
}

/* ------------------------------ consts ----------------------------- */

const SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "XAUUSD", "BTCUSD", "ETHUSD"];
const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];
const INDICATORS = [
  "ema_fast",
  "ema_slow",
  "rsi_14",
  "atr_14",
  "close",
  "volume",
  "bb_upper",
  "bb_lower",
];
const OPERATORS = ["crosses_above", "crosses_below", ">", "<", ">=", "<=", "=="];
const ACTIONS = ["buy", "sell", "close"];

const CODE_TEMPLATE = `# Strategy Lab — code strategy (Python sandbox)
# ctx API (available inside on_bar):
#   ctx.symbol      current symbol, e.g. "EURUSD"
#   ctx.timeframe   bar timeframe, e.g. "H1"
#   ctx.bars(n)     last n closed bars: [{ts, open, high, low, close, volume}, ...]
#   ctx.price       latest close price
#   ctx.position    current net position size (0 when flat)
#   ctx.buy(size_pct, reason="")   emit a buy intent (size in % of equity)
#   ctx.sell(size_pct, reason="")  emit a sell intent
#   ctx.close(reason="")           flatten the position
#   ctx.log(msg)    write to the strategy log

def on_bar(ctx):
    bars = ctx.bars(20)
    if len(bars) < 20:
        return
    fast = sum(b["close"] for b in bars[-5:]) / 5
    slow = sum(b["close"] for b in bars[-20:]) / 20
    if fast > slow and ctx.position <= 0:
        ctx.buy(10, "fast EMA above slow EMA")
    elif fast < slow and ctx.position >= 0:
        ctx.sell(10, "fast EMA below slow EMA")
`;

const KIND_STYLE: Record<string, string> = {
  builder: "bg-sky-500/10 text-sky-400 border-sky-500/30",
  code: "bg-violet-500/10 text-violet-400 border-violet-500/30",
  webhook: "bg-warn-soft text-warn border-warn/30",
  external: "bg-zinc-500/10 text-muted-foreground border-zinc-500/30",
};

function KindBadge({ kind }: { kind: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize",
        KIND_STYLE[kind] ?? KIND_STYLE.external
      )}
    >
      {kind}
    </span>
  );
}

function genSecret(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function CodeBlock({ text }: { text: string }) {
  return (
    <pre className="max-h-48 overflow-auto rounded-lg border border-border bg-background p-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
      {text}
    </pre>
  );
}

/* ---------------------------- builder tab -------------------------- */

interface RuleRow {
  indicator: string;
  op: string;
  value: string;
}

function BuilderTab({
  strategies,
  loading,
  reload,
  secret,
}: {
  strategies: LabStrategy[];
  loading: boolean;
  reload: () => void;
  secret: string;
}) {
  const [createOpen, setCreateOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testFor, setTestFor] = useState<LabStrategy | null>(null);
  const [test, setTest] = useState<TestResponse | null>(null);

  // create form
  const [name, setName] = useState("");
  const [kind, setKind] = useState<StrategyKind>("builder");
  const [symbol, setSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("H1");
  const [rows, setRows] = useState<RuleRow[]>([
    { indicator: "ema_fast", op: "crosses_above", value: "" },
  ]);
  const [action, setAction] = useState("buy");
  const [sizePct, setSizePct] = useState("10");
  const [code, setCode] = useState(CODE_TEMPLATE);

  const addRow = () =>
    setRows((r) => [...r, { indicator: "rsi_14", op: "<", value: "30" }]);
  const setRow = (i: number, patch: Partial<RuleRow>) =>
    setRows((r) => r.map((row, idx) => (idx === i ? { ...row, ...patch } : row)));
  const delRow = (i: number) => setRows((r) => r.filter((_, idx) => idx !== i));

  const create = async () => {
    if (!name.trim()) {
      toast.error("Name is required");
      return;
    }
    setBusy(true);
    const config: Record<string, unknown> = {};
    let codeBody: string | undefined;
    if (kind === "builder") {
      config.rules = rows
        .filter((r) => r.indicator && r.op)
        .map((r) => ({
          indicator: r.indicator,
          op: r.op,
          value: r.value.trim() === "" ? null : Number(r.value),
        }));
      config.action = action;
      config.size_pct = Number(sizePct) || 10;
    } else if (kind === "webhook") {
      config.secret = secret;
    } else if (kind === "code") {
      codeBody = code;
    }
    const res = await api.post<LabStrategy>("lab/strategies", {
      name,
      kind,
      config,
      code: codeBody,
      symbol,
      timeframe,
    });
    setBusy(false);
    if (res.ok) {
      toast.success("Strategy created as draft — activate when ready");
      setCreateOpen(false);
      setName("");
      reload();
    } else {
      toast.error("Create failed");
    }
  };

  const toggle = async (s: LabStrategy) => {
    const next: StrategyStatus = s.status === "active" ? "paused" : "active";
    const res = await api.patch<LabStrategy>(`lab/strategies/${s.id}`, { status: next });
    if (res.ok) {
      toast.success(`Strategy ${next === "active" ? "activated" : "paused"}`);
      reload();
    } else {
      toast.error("Status update failed");
    }
  };

  const runTest = async (s: LabStrategy) => {
    setTestingId(s.id);
    setTest(null);
    setTestFor(s);
    const res = await api.post<TestResponse>(`lab/strategies/${s.id}/test`);
    setTestingId(null);
    if (res.ok) {
      setTest(res.data);
    } else {
      setTest({ intents: [], ok: false, error: "Test request failed" });
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          Builder + code strategies. Test against live bars before activating.
        </p>
        <Button
          onClick={() => setCreateOpen(true)}
          className="bg-amber-500 text-zinc-950 hover:bg-primary"
        >
          <Plus className="mr-1 h-4 w-4" /> New Strategy
        </Button>
      </div>

      {loading && strategies.length === 0 ? (
        <SkeletonRows rows={3} />
      ) : strategies.length === 0 ? (
        <EmptyState
          icon={<FlaskConical className="h-6 w-6" />}
          title="No strategies yet"
          hint="Create a builder strategy from visual rules, or write Python directly."
        />
      ) : (
        <div className="space-y-3">
          {strategies.map((s) => (
            <div key={s.id} className="rounded-xl border border-border bg-card/60 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-foreground">{s.name}</span>
                    <KindBadge kind={s.kind} />
                    <StatusBadge status={s.status} />
                    {s.kind === "code" && s.language && (
                      <span className="text-xs text-muted-foreground/60">{s.language}</span>
                    )}
                  </div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {s.symbol} · {s.timeframe} · created {shortTs(s.created_at)} · last run{" "}
                    {s.last_run_at ? fmtTime(s.last_run_at) : "never"}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-8 border-input"
                    disabled={testingId === s.id}
                    onClick={() => runTest(s)}
                  >
                    {testingId === s.id ? (
                      <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <TestTube2 className="mr-1 h-3.5 w-3.5" />
                    )}
                    Test
                  </Button>
                  <div className="flex items-center gap-2 rounded-lg border border-border bg-background/60 px-3 py-1.5">
                    {s.status === "active" ? (
                      <Pause className="h-3.5 w-3.5 text-warn" />
                    ) : (
                      <Play className="h-3.5 w-3.5 text-muted-foreground" />
                    )}
                    <Switch
                      checked={s.status === "active"}
                      onCheckedChange={() => toggle(s)}
                      aria-label={`toggle ${s.name}`}
                    />
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* create dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-h-[85vh] max-w-xl overflow-y-auto border-border bg-background">
          <DialogHeader>
            <DialogTitle>New Strategy</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Name</Label>
                <Input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="EURUSD Momentum"
                />
              </div>
              <div className="space-y-1.5">
                <Label>Kind</Label>
                <Select value={kind} onValueChange={(v) => setKind(v as StrategyKind)}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="builder">Builder (visual rules)</SelectItem>
                    <SelectItem value="code">Code (Python)</SelectItem>
                    <SelectItem value="webhook">Webhook</SelectItem>
                    <SelectItem value="external">External runner</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Symbol</Label>
                <Select value={symbol} onValueChange={setSymbol}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {SYMBOLS.map((s) => (
                      <SelectItem key={s} value={s}>
                        {s}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Timeframe</Label>
                <Select value={timeframe} onValueChange={setTimeframe}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {TIMEFRAMES.map((t) => (
                      <SelectItem key={t} value={t}>
                        {t}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            {kind === "builder" && (
              <div className="space-y-3 rounded-lg border border-border bg-card/60 p-3">
                <Label className="text-xs uppercase tracking-wider text-muted-foreground">
                  Entry rules (all must match)
                </Label>
                {rows.map((r, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <Select value={r.indicator} onValueChange={(v) => setRow(i, { indicator: v })}>
                      <SelectTrigger className="w-full min-w-0 flex-1">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent className="border-border bg-background">
                        {INDICATORS.map((ind) => (
                          <SelectItem key={ind} value={ind}>
                            {ind}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <Select value={r.op} onValueChange={(v) => setRow(i, { op: v })}>
                      <SelectTrigger className="w-36 shrink-0">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent className="border-border bg-background">
                        {OPERATORS.map((op) => (
                          <SelectItem key={op} value={op}>
                            {op}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <Input
                      className="w-24 shrink-0"
                      value={r.value}
                      onChange={(e) => setRow(i, { value: e.target.value })}
                      placeholder="value"
                    />
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-8 shrink-0 px-2 text-down"
                      onClick={() => delRow(i)}
                      disabled={rows.length <= 1}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ))}
                <Button
                  size="sm"
                  variant="outline"
                  className="h-8 border-input"
                  onClick={addRow}
                >
                  <Plus className="mr-1 h-3.5 w-3.5" /> Add rule
                </Button>
                <div className="grid grid-cols-2 gap-3 pt-1">
                  <div className="space-y-1.5">
                    <Label>Action</Label>
                    <Select value={action} onValueChange={setAction}>
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent className="border-border bg-background">
                        {ACTIONS.map((a) => (
                          <SelectItem key={a} value={a}>
                            {a}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1.5">
                    <Label>Size (% of equity)</Label>
                    <Input
                      type="number"
                      value={sizePct}
                      onChange={(e) => setSizePct(e.target.value)}
                    />
                  </div>
                </div>
              </div>
            )}

            {kind === "code" && (
              <div className="space-y-1.5">
                <Label>Python strategy</Label>
                <Textarea
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  rows={14}
                  spellCheck={false}
                  className="font-mono text-xs leading-relaxed"
                />
                <p className="text-xs text-muted-foreground">
                  Implement <span className="font-mono text-muted-foreground">on_bar(ctx)</span> — the ctx
                  API is documented in the template comments.
                </p>
              </div>
            )}

            {kind === "webhook" && (
              <div className="rounded-lg border border-border bg-card/60 p-3 text-sm text-muted-foreground">
                External systems POST signals to the lab webhook. Your signing secret is stored in
                the strategy config:{" "}
                <span className="break-all font-mono text-xs text-warn">{secret || "…"}</span>
              </div>
            )}

            {kind === "external" && (
              <div className="rounded-lg border border-border bg-card/60 p-3 text-sm text-muted-foreground">
                The strategy is served by an SRP runner — register the endpoint in the Runners tab.
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={create}
              disabled={busy}
              className="bg-amber-500 text-zinc-950 hover:bg-primary"
            >
              Create Strategy
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* test result dialog */}
      <Dialog
        open={!!testFor}
        onOpenChange={(o) => {
          if (!o) {
            setTestFor(null);
            setTest(null);
          }
        }}
      >
        <DialogContent className="max-w-2xl border-border bg-background">
          <DialogHeader>
            <DialogTitle>Test run — {testFor?.name}</DialogTitle>
          </DialogHeader>
          {!test ? (
            <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> Evaluating rules against recent bars…
            </div>
          ) : !test.ok ? (
            <div className="rounded-lg border border-down/30 bg-down-soft p-3 text-sm text-red-300">
              {test.error ?? "Strategy returned an error."}
            </div>
          ) : test.intents.length === 0 ? (
            <EmptyState
              icon={<TestTube2 className="h-6 w-6" />}
              title="No intents generated"
              hint="Rules did not fire on the evaluated window — nothing to execute."
            />
          ) : (
            <div className="max-h-80 overflow-y-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="py-2">Action</th>
                    <th>Size %</th>
                    <th>Reason</th>
                    <th>Bar time</th>
                  </tr>
                </thead>
                <tbody>
                  {test.intents.map((it, i) => (
                    <tr key={i} className="border-b border-border/50">
                      <td className="py-2">
                        {it.action === "buy" || it.action === "sell" ? (
                          <SideTag side={it.action} />
                        ) : (
                          <span className="rounded bg-accent px-1.5 py-0.5 text-xs font-bold uppercase text-foreground/80">
                            {it.action}
                          </span>
                        )}
                      </td>
                      <td className="py-2 font-mono tabular-nums text-foreground/80">
                        {fmtNum(it.size_pct, 1)}%
                      </td>
                      <td className="max-w-56 truncate py-2 text-xs text-muted-foreground">
                        {it.reason || "—"}
                      </td>
                      <td className="py-2 text-xs text-muted-foreground">{fmtTime(it.bar_ts)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* ---------------------------- signals tab -------------------------- */

function SignalsTab({
  signals,
  strategies,
  hookUrl,
  secret,
}: {
  signals: LabSignal[];
  strategies: LabStrategy[];
  hookUrl: string;
  secret: string;
}) {
  const nameOf = (id: string) => strategies.find((s) => s.id === id)?.name ?? id.slice(0, 8);
  const curl = [
    `curl -X POST ${hookUrl || "<app-origin>/api/proxy/lab/webhook"} \\`,
    `  -H "Content-Type: application/json" \\`,
    `  -H "X-Lab-Secret: ${secret || "<secret>"}" \\`,
    `  -d '{"action":"buy","symbol":"EURUSD","price":1.0850,"size_pct":10}'`,
  ].join("\n");

  const copy = (text: string, what: string) => {
    navigator.clipboard
      .writeText(text)
      .then(() => toast.success(`${what} copied`))
      .catch(() => toast.error("Clipboard unavailable"));
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-border bg-card/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Webhook className="h-4 w-4 text-warn" /> Webhook setup
        </h3>
        <div className="space-y-3">
          <div>
            <Label className="text-xs uppercase tracking-wider text-muted-foreground">Endpoint URL</Label>
            <div className="mt-1 flex items-center gap-2">
              <code className="flex-1 overflow-x-auto rounded-lg border border-border bg-background px-3 py-2 font-mono text-xs text-foreground/80">
                {hookUrl || "…"}
              </code>
              <Button
                size="sm"
                variant="outline"
                className="h-9 border-input"
                onClick={() => copy(hookUrl, "URL")}
              >
                <ClipboardCopy className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
          <div>
            <Label className="text-xs uppercase tracking-wider text-muted-foreground">Signing secret</Label>
            <div className="mt-1 flex items-center gap-2">
              <code className="flex-1 overflow-x-auto rounded-lg border border-border bg-background px-3 py-2 font-mono text-xs text-warn">
                {secret || "…"}
              </code>
              <Button
                size="sm"
                variant="outline"
                className="h-9 border-input"
                onClick={() => copy(secret, "Secret")}
              >
                <ClipboardCopy className="h-3.5 w-3.5" />
              </Button>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              Stored in the webhook strategy config — send it in the <span className="font-mono">X-Lab-Secret</span> header.
            </p>
          </div>
          <div>
            <Label className="text-xs uppercase tracking-wider text-muted-foreground">Example</Label>
            <div className="relative mt-1">
              <CodeBlock text={curl} />
              <Button
                size="sm"
                variant="outline"
                className="absolute right-2 top-2 h-7 border-input bg-card"
                onClick={() => copy(curl, "curl example")}
              >
                <ClipboardCopy className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground/90">
          <Radio className="h-4 w-4 text-warn" /> Recent signals
        </h3>
        {signals.length === 0 ? (
          <EmptyState
            icon={<Radio className="h-6 w-6" />}
            title="No signals yet"
            hint="Active strategies and webhook posts land here."
          />
        ) : (
          <div className="max-h-96 overflow-auto rounded-lg border border-border">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-card">
                <tr className="border-b border-border text-left text-xs uppercase tracking-wider text-muted-foreground">
                  <th className="px-3 py-2 font-medium">Time</th>
                  <th className="px-3 py-2 font-medium">Strategy</th>
                  <th className="px-3 py-2 font-medium">Source</th>
                  <th className="px-3 py-2 font-medium">Symbol</th>
                  <th className="px-3 py-2 font-medium">Side</th>
                  <th className="px-3 py-2 text-right font-medium">Price</th>
                  <th className="px-3 py-2 text-right font-medium">Size</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {signals.map((s) => (
                  <tr key={s.id} className="border-b border-border/50 last:border-0">
                    <td className="px-3 py-2 text-xs text-muted-foreground">{fmtTime(s.created_at)}</td>
                    <td className="px-3 py-2 text-foreground/80">{nameOf(s.strategy_id)}</td>
                    <td className="px-3 py-2 text-xs text-muted-foreground">{s.source}</td>
                    <td className="px-3 py-2 font-mono text-xs text-foreground/80">{s.symbol}</td>
                    <td className="px-3 py-2">
                      <SideTag side={s.side} />
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-foreground/80">
                      {fmtNum(s.price, s.price >= 100 ? 2 : 5)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-foreground/80">
                      {fmtNum(s.size, 2)}
                    </td>
                    <td className="px-3 py-2">
                      <StatusBadge status={s.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

/* ---------------------------- runners tab -------------------------- */

function RunnersTab({ runners, loading, reload }: { runners: LabRunner[]; loading: boolean; reload: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);

  const create = async () => {
    if (!name.trim() || !url.trim()) {
      toast.error("Name and endpoint URL are required");
      return;
    }
    setBusy(true);
    const res = await api.post<LabRunner>("lab/runners", { name, endpoint_url: url });
    setBusy(false);
    if (res.ok) {
      toast.success("Runner registered");
      setOpen(false);
      setName("");
      setUrl("");
      reload();
    } else {
      toast.error("Create failed");
    }
  };

  const remove = async (r: LabRunner) => {
    const res = await api.del(`lab/runners/${r.id}`);
    if (res.ok) {
      toast.success("Runner removed");
      reload();
    } else {
      toast.error("Delete not available for this runner");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          SRP (Strategy Runner Protocol) endpoints — external processes that serve strategies.
        </p>
        <Button onClick={() => setOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
          <Plus className="mr-1 h-4 w-4" /> Add Runner
        </Button>
      </div>

      {loading && runners.length === 0 ? (
        <SkeletonRows rows={3} />
      ) : runners.length === 0 ? (
        <EmptyState
          icon={<Server className="h-6 w-6" />}
          title="No runners registered"
          hint="Point an external strategy process at the lab and register its endpoint here."
        />
      ) : (
        <div className="space-y-2">
          {runners.map((r) => (
            <div
              key={r.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card/60 px-4 py-3"
            >
              <div className="flex min-w-0 items-center gap-3">
                <Server className="h-4 w-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-medium text-foreground/90">
                    {r.name} <StatusBadge status={r.status} />
                  </div>
                  <div className="truncate font-mono text-xs text-muted-foreground">{r.endpoint_url}</div>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs text-muted-foreground">
                  last seen {r.last_seen ? fmtTime(r.last_seen) : "never"}
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-8 px-2 text-down"
                  onClick={() => remove(r)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="border-border bg-background">
          <DialogHeader>
            <DialogTitle>Add SRP Runner</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label>Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="hedge-runner-1" />
            </div>
            <div className="space-y-1.5">
              <Label>Endpoint URL</Label>
              <Input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="http://127.0.0.1:9001/srp"
                className="font-mono text-xs"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={create} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              Register Runner
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* ----------------------------- import tab -------------------------- */

function ImportPanel({
  title,
  icon,
  placeholder,
  which,
  onDraftCreated,
}: {
  title: string;
  icon: ReactNode;
  placeholder: string;
  which: "ea" | "pine";
  onDraftCreated: () => void;
}) {
  const [text, setText] = useState("");
  const [result, setResult] = useState<ImportResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);

  const doImport = async () => {
    if (!text.trim()) {
      toast.error("Paste the source code first");
      return;
    }
    setBusy(true);
    setResult(null);
    const res = await api.post<ImportResponse>(`lab/import/${which}`, { text });
    setBusy(false);
    if (res.ok) {
      setResult(res.data);
      toast.success("Source parsed");
    } else {
      toast.error("Import failed — check the log output");
    }
  };

  const createDraft = async () => {
    if (!result?.config) return;
    setCreating(true);
    const res = await api.post<LabStrategy>("lab/strategies", {
      name: `${which === "ea" ? "Imported EA" : "Imported Pine"} — ${new Date().toLocaleDateString()}`,
      kind: "builder",
      config: result.config,
      symbol: "EURUSD",
      timeframe: "H1",
    });
    setCreating(false);
    if (res.ok) {
      toast.success("Draft strategy created — review it in the Builder tab");
      setText("");
      setResult(null);
      onDraftCreated();
    } else {
      toast.error("Draft creation failed");
    }
  };

  return (
    <div className="rounded-xl border border-border bg-card/60 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground/90">
        {icon} {title}
      </h3>
      <Textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={10}
        spellCheck={false}
        placeholder={placeholder}
        className="font-mono text-xs leading-relaxed"
      />
      <div className="mt-3 flex items-center gap-2">
        <Button
          onClick={doImport}
          disabled={busy}
          className="bg-amber-500 text-zinc-950 hover:bg-primary"
        >
          {busy ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Upload className="mr-1 h-4 w-4" />}
          Parse source
        </Button>
        {result?.ok && result.config && (
          <Button variant="outline" className="border-input" onClick={createDraft} disabled={creating}>
            {creating ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Check className="mr-1 h-4 w-4" />}
            Create draft strategy
          </Button>
        )}
      </div>

      {result && (
        <div className="mt-4 space-y-3">
          <div className="flex items-center gap-2">
            {result.ok ? (
              <span className="rounded-md border border-up/30 bg-up-soft px-2 py-0.5 text-xs font-medium text-up">
                parsed
              </span>
            ) : (
              <span className="rounded-md border border-down/30 bg-down-soft px-2 py-0.5 text-xs font-medium text-down">
                failed
              </span>
            )}
            {result.needs_review && (
              <span className="rounded-md border border-warn/30 bg-warn-soft px-2 py-0.5 text-xs font-medium text-warn">
                needs review
              </span>
            )}
          </div>
          {result.findings.length > 0 && (
            <ul className="space-y-1 rounded-lg border border-border bg-background/50 p-3">
              {result.findings.map((f, i) => (
                <li key={i} className="flex items-start gap-2 text-xs text-muted-foreground">
                  <span className="mt-0.5 text-warn">•</span> {f}
                </li>
              ))}
            </ul>
          )}
          {result.config && (
            <div>
              <span className="text-xs uppercase tracking-wider text-muted-foreground">Mapped config</span>
              <div className="mt-1">
                <CodeBlock text={JSON.stringify(result.config, null, 2)} />
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ImportTab({ onDraftCreated }: { onDraftCreated: () => void }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <ImportPanel
        which="ea"
        title="Import EA source (MQL)"
        icon={<FileCode2 className="h-4 w-4 text-warn" />}
        placeholder="// paste EA / indicator .mq4 / .mq5 source here…"
        onDraftCreated={onDraftCreated}
      />
      <ImportPanel
        which="pine"
        title="Import Pine Script"
        icon={<Braces className="h-4 w-4 text-warn" />}
        placeholder="//@version=5\n// paste Pine Script source here…"
        onDraftCreated={onDraftCreated}
      />
    </div>
  );
}

/* ------------------------------ main view -------------------------- */

export function LabView() {
  const [tab, setTab] = useState("builder");
  const [strategies, setStrategies] = useState<LabStrategy[]>([]);
  const [signals, setSignals] = useState<LabSignal[]>([]);
  const [runners, setRunners] = useState<LabRunner[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [hookUrl, setHookUrl] = useState("");
  const [secret, setSecret] = useState("");

  // webhook URL + stable generated secret (client-side only)
  useEffect(() => {
    setHookUrl(`${window.location.origin}/api/proxy/lab/webhook`);
    let s = window.localStorage.getItem("emporion.lab.webhookSecret");
    if (!s) {
      s = genSecret();
      window.localStorage.setItem("emporion.lab.webhookSecret", s);
    }
    setSecret(s);
  }, []);

  const load = useCallback(async () => {
    const [st, sg, rn] = await Promise.all([
      api.get<LabStrategy[] | { items?: LabStrategy[] }>("lab/strategies"),
      api.get<LabSignal[] | { items?: LabSignal[] }>("lab/signals"),
      api.get<LabRunner[] | { items?: LabRunner[] }>("lab/runners"),
    ]);
    if (st.ok) {
      const list = Array.isArray(st.data) ? st.data : st.data?.items ?? [];
      setStrategies(list);
      setError(null);
    } else {
      setError("Strategy Lab service is not reachable yet.");
    }
    if (sg.ok) setSignals(Array.isArray(sg.data) ? sg.data : sg.data?.items ?? []);
    if (rn.ok) setRunners(Array.isArray(rn.data) ? rn.data : rn.data?.items ?? []);
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 12000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Strategy Lab"
        sub="Build, code, import and wire strategies — visual rules, Python sandbox, webhooks and external runners"
        icon={<FlaskConical className="h-5 w-5" />}
        action={
          <span className="rounded-md border border-border bg-card px-2 py-1 text-xs text-muted-foreground">
            {strategies.length} strategies · {signals.length} signals
          </span>
        }
      />

      {error && strategies.length === 0 && !loading ? (
        <div className="rounded-xl border border-warn/30 bg-amber-500/5 p-4 text-sm text-warn">
          {error} — the lab engine may still be booting; retrying automatically.
        </div>
      ) : null}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="bg-card">
          <TabsTrigger value="builder">Builder</TabsTrigger>
          <TabsTrigger value="signals">Signals</TabsTrigger>
          <TabsTrigger value="runners">Runners</TabsTrigger>
          <TabsTrigger value="import">Import</TabsTrigger>
        </TabsList>
        <TabsContent value="builder" className="mt-4">
          <BuilderTab
            strategies={strategies.filter((s) => s.kind === "builder" || s.kind === "code")}
            loading={loading}
            reload={load}
            secret={secret}
          />
        </TabsContent>
        <TabsContent value="signals" className="mt-4">
          <SignalsTab signals={signals} strategies={strategies} hookUrl={hookUrl} secret={secret} />
        </TabsContent>
        <TabsContent value="runners" className="mt-4">
          <RunnersTab runners={runners} loading={loading} reload={load} />
        </TabsContent>
        <TabsContent value="import" className="mt-4">
          <ImportTab
            onDraftCreated={() => {
              load();
              setTab("builder");
            }}
          />
        </TabsContent>
      </Tabs>

      <p className="flex items-center gap-1.5 text-xs text-muted-foreground/60">
        <Code2 className="h-3 w-3" /> strategies run on the paper engine until you hook them to a
        live account
      </p>
    </div>
  );
}
