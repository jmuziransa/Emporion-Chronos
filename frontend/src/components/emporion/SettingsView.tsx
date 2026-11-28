"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, fmtMoney, fmtNum, fmtTime } from "@/lib/api";
import type { BrokerAccount } from "@/lib/types";
import { EmptyState, SkeletonRows, StatusBadge } from "./bits";
import { BetaBadge, ListRow, PLATFORM_LABELS, SimBadge, Toolbar, itemsOf, platformLabel } from "./v3/shared";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { Progress } from "@/components/ui/progress";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  Bell,
  Cable,
  CreditCard,
  FileText,
  KeyRound,
  Mail,
  MessageSquare,
  Plus,
  Send,
  Terminal,
  Trash2,
  Wallet,
  Webhook as WebhookIcon,
} from "lucide-react";

/* ------------------------------------------------------------------- types */

interface Adapter {
  id: string;
  title: string;
  repo: string;
  category: string;
  integration: string;
  status: string;
  capabilities: string[];
  install: string;
  notes: string | null;
}

interface Channel {
  id: string;
  kind: string;
  label?: string | null;
  enabled?: boolean;
  config?: Record<string, unknown> | null;
}

interface OutboxRow {
  id: string;
  kind?: string;
  channel?: string;
  target?: string;
  status?: string;
  detail?: string | null;
  created_at?: string;
}

interface Plan {
  id: string;
  name?: string;
  title?: string;
  price_monthly?: number;
  price?: number;
  features?: string[];
  description?: string;
}

interface SubscriptionInfo {
  plan_id?: string;
  plan?: string | { name?: string };
  plan_name?: string;
  plan_code?: string;
  status?: string;
  current_period_end?: string;
}

interface UsageItem {
  label?: string;
  metric?: string;
  name?: string;
  used?: number;
  value?: number;
  limit?: number;
  max?: number;
  unit?: string;
}

interface Invoice {
  id: string;
  amount?: number;
  total?: number;
  status?: string;
  created_at?: string;
  period?: string;
}

interface BridgePlatform {
  terminals?: number | Array<unknown>;
  terminals_seen_recently?: number;
  pending?: number;
  pending_commands?: number;
  display_name?: string;
}

interface BridgeStatus {
  mt5?: BridgePlatform;
  mt4?: BridgePlatform;
  platforms?: Record<string, BridgePlatform>;
}

/* ----------------------------------------------------------------- helpers */

function listOf<T>(data: unknown, ...keys: string[]): T[] {
  if (Array.isArray(data)) return data as T[];
  if (data && typeof data === "object") {
    const obj = data as Record<string, unknown>;
    for (const k of keys) {
      if (Array.isArray(obj[k])) return obj[k] as T[];
    }
  }
  return [];
}

const CHANNEL_ICONS: Record<string, React.ReactNode> = {
  email: <Mail className="h-4 w-4" />,
  telegram: <Send className="h-4 w-4" />,
  discord: <MessageSquare className="h-4 w-4" />,
  webhook: <WebhookIcon className="h-4 w-4" />,
};

/* ------------------------------------------------------------------- view */

export function SettingsView() {
  // connections
  const [accounts, setAccounts] = useState<BrokerAccount[] | null>(null);
  // integrations
  const [adapters, setAdapters] = useState<Adapter[] | null>(null);
  const [catalog, setCatalog] = useState<Array<Record<string, unknown>> | null>(null);
  // notifications
  const [channels, setChannels] = useState<Channel[] | null>(null);
  const [outbox, setOutbox] = useState<OutboxRow[] | null>(null);
  const [channelOpen, setChannelOpen] = useState(false);
  const [chDraft, setChDraft] = useState({ kind: "email", label: "", config: "" });
  const [creatingChannel, setCreatingChannel] = useState(false);
  const [deletingChannel, setDeletingChannel] = useState<Channel | null>(null);
  const [busy, setBusy] = useState(false);
  // billing
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const [sub, setSub] = useState<SubscriptionInfo | null>(null);
  const [usage, setUsage] = useState<UsageItem[] | null>(null);
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  // bridge
  const [bridge, setBridge] = useState<BridgeStatus | null>(null);
  const [bridgeMissing, setBridgeMissing] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      // connections (v2 route — verified in backend/app/api/accounts.py)
      const acc = await api.get<{ accounts?: BrokerAccount[] }>("accounts");
      if (!alive) return;
      setAccounts(acc.ok && Array.isArray(acc.data.accounts) ? acc.data.accounts : []);
      // integrations
      const [int, cat] = await Promise.all([
        api.get<{ adapters?: Adapter[] }>("api/v1/integrations"),
        api.get<unknown>("api/v1/integrations/mcp-catalog"),
      ]);
      if (!alive) return;
      setAdapters(int.ok && Array.isArray(int.data.adapters) ? int.data.adapters : []);
      setCatalog(cat.ok ? listOf<Record<string, unknown>>(cat.data, "items", "catalog", "tools") : []);
      // notifications — envelopes {ok, channels:[…]} / {ok, outbox:[…]}
      const [ch, ob] = await Promise.all([
        api.get<Channel[] | { [k: string]: unknown }>("api/v1/notifications/channels"),
        api.get<OutboxRow[] | { [k: string]: unknown }>("api/v1/notifications/outbox"),
      ]);
      if (!alive) return;
      setChannels(ch.ok ? itemsOf(ch.data, "channels") : []);
      setOutbox(ob.ok ? itemsOf(ob.data, "outbox") : []);
      // billing
      const [pl, sb, us, iv] = await Promise.all([
        api.get<unknown>("api/v1/billing/plans"),
        api.get<{ subscription?: SubscriptionInfo | null }>("api/v1/billing/subscription"),
        api.get<unknown>("api/v1/billing/usage"),
        api.get<Invoice[] | { [k: string]: unknown }>("api/v1/billing/invoices"),
      ]);
      if (!alive) return;
      setPlans(pl.ok ? listOf<Plan>(pl.data, "plans", "items") : []);
      setSub(sb.ok ? (sb.data.subscription ?? null) : null);
      setUsage(us.ok ? listOf<UsageItem>(us.data, "usage", "items", "metrics") : []);
      setInvoices(iv.ok ? itemsOf(iv.data, "invoices") : []);
      // bridges
      const br = await api.get<BridgeStatus>("api/v1/bridges/status");
      if (!alive) return;
      if (br.ok) setBridge(br.data);
      else setBridgeMissing(true);
    })();
    return () => {
      alive = false;
    };
  }, []);

  /* notification actions */
  const addChannel = async () => {
    const label = chDraft.label.trim() || chDraft.kind; // backend requires a label
    let config: Record<string, unknown> = {};
    const raw = chDraft.config.trim();
    if (raw) {
      try {
        config = JSON.parse(raw) as Record<string, unknown>;
      } catch {
        toast.error("Config must be valid JSON (or leave empty)");
        return;
      }
    }
    setCreatingChannel(true);
    const res = await api.post("api/v1/notifications/channels", {
      kind: chDraft.kind,
      label,
      config,
    });
    setCreatingChannel(false);
    if (res.ok) {
      toast.success("Channel added");
      setChannelOpen(false);
      setChDraft({ kind: "email", label: "", config: "" });
      const ch = await api.get<Channel[] | { [k: string]: unknown }>("api/v1/notifications/channels");
      setChannels(ch.ok ? itemsOf(ch.data, "channels") : []);
    } else {
      toast.error(res.status === 404 ? "Notification engine warming up" : "Could not add channel");
    }
  };

  const toggleChannel = async (c: Channel, next: boolean) => {
    const res = await api.patch(`api/v1/notifications/channels/${c.id}`, { enabled: next });
    if (res.ok) {
      setChannels((prev) => (prev ?? []).map((x) => (x.id === c.id ? { ...x, enabled: next } : x)));
    } else {
      toast.error("Could not update channel");
    }
  };

  const testChannel = async (c: Channel) => {
    // TestIn model: {subject, body, kind?} — sends through enabled channels
    const res = await api.post("api/v1/notifications/test", {
      subject: `Test — ${c.label ?? c.kind}`,
      body: "Simulated test notification from Emporion Chronos (beta).",
      kind: c.kind,
    });
    if (res.ok) toast.success(`Test notification sent to ${c.label ?? c.kind}`);
    else toast.error(res.status === 404 ? "Notification engine warming up" : "Test failed");
  };

  const doDeleteChannel = async () => {
    if (!deletingChannel) return;
    const target = deletingChannel;
    setDeletingChannel(null);
    setBusy(true);
    const res = await api.del(`api/v1/notifications/channels/${target.id}`);
    setBusy(false);
    if (res.ok) {
      toast.success("Channel removed");
      setChannels((prev) => (prev ?? []).filter((x) => x.id !== target.id));
    } else {
      toast.error("Delete failed");
    }
  };

  const configEmpty = (c: Channel) =>
    !c.config || typeof c.config !== "object" || Object.keys(c.config).length === 0;

  const planName = (p: Plan) => p.name ?? p.title ?? p.id;
  const subPlanName = sub
    ? sub.plan_name ??
      sub.plan_code ??
      (typeof sub.plan === "string" ? sub.plan : sub.plan?.name) ??
      sub.plan_id ??
      "Beta"
    : null;

  return (
    <div className="space-y-6">
      <Toolbar
        title="Settings"
        subtitle="Connections, integrations, notifications, billing and bridge setup."
      />

      <Tabs defaultValue="connections">
        <TabsList className="flex-wrap border border-border bg-background">
          <TabsTrigger value="connections">Connections</TabsTrigger>
          <TabsTrigger value="integrations">Integrations</TabsTrigger>
          <TabsTrigger value="notifications">Notifications</TabsTrigger>
          <TabsTrigger value="billing">Billing</TabsTrigger>
          <TabsTrigger value="bridge">Bridge setup</TabsTrigger>
        </TabsList>

        {/* ------------------------------------------------------ connections */}
        <TabsContent value="connections" className="mt-4 space-y-4">
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
              <Wallet className="h-4 w-4 text-warn" /> Broker Accounts
            </h3>
            {accounts === null ? (
              <SkeletonRows rows={4} />
            ) : accounts.length === 0 ? (
              <EmptyState title="No broker accounts connected" hint="Connect one from the Accounts page" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                      <th className="px-3 py-2.5">Label</th>
                      <th className="px-3 py-2.5">Platform</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5 text-right">Balance</th>
                      <th className="px-3 py-2.5 text-right">Equity</th>
                      <th className="px-3 py-2.5 text-right">Last sync</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {accounts.map((a) => (
                      <tr key={a.id} className="text-foreground/80">
                        <td className="px-3 py-2.5">
                          <div className="font-medium text-foreground">{a.label}</div>
                          <div className="font-mono text-[10px] text-muted-foreground/60">{a.login_ref}</div>
                        </td>
                        <td className="px-3 py-2.5">
                          <span className="rounded-md border border-warn/30 bg-warn-soft px-2 py-0.5 text-xs font-semibold text-warn">
                            {platformLabel(a.platform)}
                          </span>
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={a.status} />
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                          {fmtMoney(a.balance, a.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                          {fmtMoney(a.equity, a.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-right text-xs text-muted-foreground">
                          {a.last_synced_at ? fmtTime(a.last_synced_at) : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-3 text-sm font-semibold text-foreground/90">Broker registry (v3)</h3>
            <p className="mb-3 text-xs text-muted-foreground">
              Every platform class the v3 registry can reach — native bridges and adapters:
            </p>
            <div className="flex flex-wrap gap-2">
              {Object.values(PLATFORM_LABELS).map((name) => (
                <Badge key={name} variant="outline" className="border-input text-foreground/80">
                  {name}
                </Badge>
              ))}
            </div>
          </div>
        </TabsContent>

        {/* ----------------------------------------------------- integrations */}
        <TabsContent value="integrations" className="mt-4 space-y-4">
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
              <Cable className="h-4 w-4 text-warn" /> Adapter Registry
            </h3>
            <p className="mb-4 text-xs text-muted-foreground">
              Third-party repo integrations — status and install hints per adapter.
            </p>
            {adapters === null ? (
              <SkeletonRows rows={4} />
            ) : adapters.length === 0 ? (
              <EmptyState title="No adapters registered" hint="The integrations registry loads with the v3 backend" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                      <th className="px-3 py-2.5">Adapter</th>
                      <th className="px-3 py-2.5">Category</th>
                      <th className="px-3 py-2.5">Integration</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5">Capabilities</th>
                      <th className="px-3 py-2.5">Install</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {adapters.map((a) => (
                      <tr key={a.id} className="align-top text-foreground/80">
                        <td className="px-3 py-2.5">
                          <div className="font-medium text-foreground">{a.title}</div>
                          <div className="font-mono text-[10px] text-muted-foreground/60">{a.repo}</div>
                          {a.notes && <div className="mt-0.5 text-[10px] text-muted-foreground">{a.notes}</div>}
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge variant="outline" className="border-input capitalize text-muted-foreground">
                            {a.category}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-xs text-muted-foreground">{a.integration}</td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={a.status} />
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex max-w-56 flex-wrap gap-1">
                            {(a.capabilities ?? []).slice(0, 5).map((c, i) => (
                              <span key={i} className="rounded border border-input bg-background px-1.5 py-0.5 text-[10px] text-muted-foreground">
                                {c}
                              </span>
                            ))}
                            {(a.capabilities ?? []).length > 5 && (
                              <span className="text-[10px] text-muted-foreground/60">+{a.capabilities.length - 5}</span>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <code className="rounded bg-black/40 px-1.5 py-0.5 font-mono text-[10px] text-up/80">
                            {a.install}
                          </code>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-3 text-sm font-semibold text-foreground/90">MCP Catalog</h3>
            {catalog === null ? (
              <SkeletonRows rows={2} />
            ) : catalog.length === 0 ? (
              <EmptyState title="Catalog empty" hint="MCP-installable integrations appear here" />
            ) : (
              <div className="flex flex-wrap gap-2">
                {catalog.map((c, i) => (
                  <Badge key={i} variant="outline" className="border-input font-mono text-xs text-foreground/80">
                    {String(c.name ?? c.title ?? c.id ?? i)}
                  </Badge>
                ))}
              </div>
            )}
          </div>
        </TabsContent>

        {/* --------------------------------------------------- notifications */}
        <TabsContent value="notifications" className="mt-4 space-y-4">
          <div className="flex justify-end">
            <Button onClick={() => setChannelOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              <Plus className="mr-2 h-4 w-4" /> Add channel
            </Button>
          </div>
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-foreground/90">
              <Bell className="h-4 w-4 text-warn" /> Channels
            </h3>
            <p className="mb-4 text-xs text-muted-foreground">
              During beta every channel is simulated — no credentials required, nothing is sent externally.
            </p>
            {channels === null ? (
              <SkeletonRows rows={3} />
            ) : channels.length === 0 ? (
              <EmptyState title="No channels configured" hint="Add an email, Telegram, Discord or webhook channel" />
            ) : (
              <div className="space-y-2">
                {channels.map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-background px-4 py-3"
                  >
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-border bg-card text-warn">
                      {CHANNEL_ICONS[c.kind] ?? <Bell className="h-4 w-4" />}
                    </span>
                    <div className="min-w-32 flex-1">
                      <div className="text-sm font-medium text-foreground">{c.label ?? c.kind}</div>
                      <div className="flex items-center gap-2 text-xs text-muted-foreground">
                        {c.kind}
                        {configEmpty(c) ? <SimBadge /> : <span className="text-up/80">configured</span>}
                      </div>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-8 border-border bg-card"
                      onClick={() => testChannel(c)}
                    >
                      <Send className="mr-1 h-3 w-3" /> Test
                    </Button>
                    <Switch checked={Boolean(c.enabled)} onCheckedChange={(v) => toggleChannel(c, v)} />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      className="h-8 border-border bg-card text-down hover:bg-accent hover:text-red-300"
                      onClick={() => setDeletingChannel(c)}
                      aria-label="delete channel"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-4 text-sm font-semibold text-foreground/90">Outbox</h3>
            {outbox === null ? (
              <SkeletonRows rows={3} />
            ) : outbox.length === 0 ? (
              <EmptyState title="Nothing sent yet" hint="Simulated deliveries land here" />
            ) : (
              <div className="space-y-2">
                {outbox.slice(0, 15).map((o) => (
                  <div
                    key={o.id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-border bg-background px-3 py-2"
                  >
                    <div className="min-w-0">
                      <div className="text-sm text-foreground/90">
                        {o.target ?? o.channel ?? o.kind ?? "notification"}
                      </div>
                      {o.detail && <div className="truncate text-xs text-muted-foreground">{o.detail}</div>}
                    </div>
                    <div className="flex shrink-0 items-center gap-3">
                      <StatusBadge status={o.status ?? "sent"} />
                      <span className="font-mono text-[10px] text-muted-foreground/60">
                        {o.created_at ? fmtTime(o.created_at) : ""}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </TabsContent>

        {/* --------------------------------------------------------- billing */}
        <TabsContent value="billing" className="mt-4 space-y-4">
          <div className="flex items-center gap-3">
            <CreditCard className="h-4 w-4 text-warn" />
            <span className="text-sm text-foreground/80">
              <BetaBadge>Beta — everything free</BetaBadge>
            </span>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {(plans ?? []).length === 0 && plans !== null && (
              <div className="rounded-xl border border-border bg-card/60 p-4 md:col-span-2 xl:col-span-4">
                <EmptyState title="No plans published" hint="Billing engine warming up — everything stays $0.00 during beta" />
              </div>
            )}
            {plans === null &&
              Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="h-40 animate-pulse rounded-xl bg-card/60" />
              ))}
            {(plans ?? []).map((p) => (
              <div key={p.id} className="flex flex-col rounded-xl border border-border bg-card/60 p-5">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-foreground">{planName(p)}</span>
                  {subPlanName && planName(p).toLowerCase() === subPlanName.toLowerCase() && (
                    <Badge className="bg-up-soft text-up" variant="outline">
                      current
                    </Badge>
                  )}
                </div>
                <div className="mt-3">
                  <span className="font-mono text-2xl font-semibold text-up">$0.00</span>
                  <span className="text-xs text-muted-foreground"> / month</span>
                </div>
                <p className="mt-1 text-[10px] uppercase tracking-wider text-warn/70">free during beta</p>
                <ul className="mt-3 space-y-1">
                  {(p.features ?? []).slice(0, 5).map((f, i) => (
                    <li key={i} className="text-xs text-muted-foreground">
                      · {f}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
          {sub && (
            <div className="rounded-xl border border-border bg-card/60 p-5">
              <h3 className="mb-2 text-sm font-semibold text-foreground/90">Current subscription</h3>
              <ListRow label="Plan" value={subPlanName ?? "Beta"} sub="$0.00 / month" />
              <ListRow label="Status" value={<StatusBadge status={sub.status ?? "active"} />} />
              <ListRow
                label="Renews"
                value={sub.current_period_end ? new Date(sub.current_period_end).toLocaleDateString() : "—"}
              />
            </div>
          )}
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-4 text-sm font-semibold text-foreground/90">Usage</h3>
            {usage === null ? (
              <SkeletonRows rows={3} />
            ) : usage.length === 0 ? (
              <EmptyState title="No usage tracked yet" hint="Usage meters appear as you use the platform" />
            ) : (
              <div className="space-y-4">
                {usage.map((u, i) => {
                  const label = u.label ?? u.metric ?? u.name ?? `meter ${i + 1}`;
                  const used = Number(u.used ?? u.value ?? 0);
                  const limit = Number(u.limit ?? u.max ?? 0);
                  const pct = limit > 0 ? Math.min(100, (used / limit) * 100) : 0;
                  return (
                    <div key={i}>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-foreground/80">{label}</span>
                        <span className="font-mono text-muted-foreground">
                          {fmtNum(used, 0)}
                          {limit > 0 ? ` / ${fmtNum(limit, 0)}${u.unit ?? ""}` : u.unit ?? ""}
                        </span>
                      </div>
                      <Progress value={pct} className="h-2 bg-accent" />
                    </div>
                  );
                })}
              </div>
            )}
          </div>
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-foreground/90">
              <FileText className="h-4 w-4 text-warn" /> Invoices
            </h3>
            {invoices === null ? (
              <SkeletonRows rows={3} />
            ) : invoices.length === 0 ? (
              <EmptyState title="No invoices" hint="Beta — everything is $0.00" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                      <th className="px-3 py-2">Invoice</th>
                      <th className="px-3 py-2">Date</th>
                      <th className="px-3 py-2">Period</th>
                      <th className="px-3 py-2 text-right">Amount</th>
                      <th className="px-3 py-2 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {invoices.map((iv) => (
                      <tr key={iv.id} className="text-foreground/80">
                        <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{iv.id.slice(0, 12)}</td>
                        <td className="px-3 py-2 text-xs">
                          {iv.created_at ? new Date(iv.created_at).toLocaleDateString() : "—"}
                        </td>
                        <td className="px-3 py-2 text-xs text-muted-foreground">{iv.period ?? "—"}</td>
                        <td className="px-3 py-2 text-right font-mono tabular-nums text-foreground/90">
                          {fmtMoney(iv.amount ?? iv.total ?? 0)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          <StatusBadge status={iv.status ?? "paid"} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </TabsContent>

        {/* ----------------------------------------------------- bridge setup */}
        <TabsContent value="bridge" className="mt-4 space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            {[
              { key: "mt5", title: "MetaTrader 5 Bridge" },
              { key: "mt4", title: "MetaTrader 4 Bridge" },
            ].map((b) => {
              const st = bridge?.platforms?.[b.key] ?? bridge?.[b.key as keyof BridgeStatus] as BridgePlatform | undefined;
              const terminals = Array.isArray(st?.terminals)
                ? st.terminals.length
                : st?.terminals_seen_recently ?? st?.terminals ?? 0;
              const pending = st?.pending_commands ?? st?.pending ?? 0;
              return (
                <div key={b.key} className="rounded-xl border border-border bg-card/60 p-5">
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground/90">
                    <Terminal className="h-4 w-4 text-warn" /> {b.title}
                  </h3>
                  {bridgeMissing ? (
                    <p className="text-xs text-warn/80">Bridge engine warming up — no status yet.</p>
                  ) : (
                    <div className="grid grid-cols-2 gap-3">
                      <div className="rounded-lg border border-border bg-background p-3 text-center">
                        <div className="font-mono text-2xl font-semibold text-foreground">
                          {fmtNum(terminals, 0)}
                        </div>
                        <div className="text-[10px] uppercase tracking-wider text-muted-foreground">terminals online</div>
                      </div>
                      <div className="rounded-lg border border-border bg-background p-3 text-center">
                        <div className="font-mono text-2xl font-semibold text-warn">
                          {fmtNum(pending, 0)}
                        </div>
                        <div className="text-[10px] uppercase tracking-wider text-muted-foreground">pending commands</div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <div className="rounded-xl border border-border bg-card/60 p-5">
            <h3 className="mb-4 text-sm font-semibold text-foreground/90">Setup instructions</h3>
            <ol className="space-y-4 text-sm text-muted-foreground">
              <li className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-warn/30 bg-warn-soft font-mono text-xs text-warn">
                  1
                </span>
                <div>
                  Copy the EA from the repo onto your machine:
                  <div className="mt-1.5 space-y-1">
                    <div className="rounded-md border border-border bg-black/40 px-2 py-1 font-mono text-xs text-muted-foreground">
                      MetaTrader 5 EA — <span className="text-up/80">backend/app/bridges/mt5/ea/EmporionChronos.mq5</span>
                    </div>
                    <div className="rounded-md border border-border bg-black/40 px-2 py-1 font-mono text-xs text-muted-foreground">
                      MetaTrader 4 EA — <span className="text-up/80">backend/app/bridges/mt4/ea/EmporionChronos.mq4</span>
                    </div>
                  </div>
                </div>
              </li>
              <li className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-warn/30 bg-warn-soft font-mono text-xs text-warn">
                  2
                </span>
                <div>
                  In the terminal open <span className="text-foreground/90">Tools → Options → Expert Advisors</span> and
                  allow WebRequest for this URL:
                  <div className="mt-1.5 rounded-md border border-border bg-black/40 px-2 py-1 font-mono text-xs text-up/80">
                    http://backend:8000
                  </div>
                  <div className="mt-1 text-[10px] text-muted-foreground/60">
                    (use http://localhost:8000 when running without Docker)
                  </div>
                </div>
              </li>
              <li className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-warn/30 bg-warn-soft font-mono text-xs text-warn">
                  3
                </span>
                <div>
                  Attach the EA to any chart — it polls the bridge and executes commands on your
                  account automatically.
                </div>
              </li>
              <li className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-warn/30 bg-warn-soft font-mono text-xs text-warn">
                  4
                </span>
                <div className="w-full">
                  <div className="mb-1.5 flex items-center gap-1.5 text-foreground/80">
                    <KeyRound className="h-3.5 w-3.5 text-warn" /> Shared bridge token (set in backend env)
                  </div>
                  <Input
                    readOnly
                    type="password"
                    placeholder="set EMPORION_BRIDGE_TOKEN"
                    className="max-w-sm border-border bg-background font-mono text-xs"
                  />
                  <div className="mt-1 text-[10px] text-muted-foreground/60">
                    Empty in localhost dev — set EMPORION_BRIDGE_TOKEN on the backend to require auth.
                  </div>
                </div>
              </li>
            </ol>
            <p className="mt-4 border-t border-border pt-3 text-xs text-muted-foreground">
              Chronos Bridge is our own MetaTrader 4 / MetaTrader 5 implementation — no third-party
              bridge or vendor DLL required.
            </p>
          </div>
        </TabsContent>
      </Tabs>

      {/* channel delete confirm */}
      <AlertDialog open={deletingChannel !== null} onOpenChange={(o) => !o && setDeletingChannel(null)}>
        <AlertDialogContent className="border-border bg-background">
          <AlertDialogHeader>
            <AlertDialogTitle>Remove channel “{deletingChannel?.label ?? deletingChannel?.kind}”?</AlertDialogTitle>
            <AlertDialogDescription>
              Automations that notify this channel will fall back to the outbox only.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-border bg-card">Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={doDeleteChannel} className="bg-red-600 text-white hover:bg-red-500">
              Remove
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* add channel dialog */}
      <Dialog open={channelOpen} onOpenChange={setChannelOpen}>
        <DialogContent className="border-border bg-background sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add notification channel</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">Kind</Label>
                <Select value={chDraft.kind} onValueChange={(v) => setChDraft({ ...chDraft, kind: v })}>
                  <SelectTrigger className="border-border bg-background text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    {["email", "telegram", "discord", "webhook"].map((k) => (
                      <SelectItem key={k} value={k} className="capitalize">
                        {k}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">Label</Label>
                <Input
                  value={chDraft.label}
                  onChange={(e) => setChDraft({ ...chDraft, label: e.target.value })}
                  placeholder="Desk alerts"
                  className="border-border bg-background text-sm"
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Config (JSON, optional)</Label>
              <Textarea
                value={chDraft.config}
                onChange={(e) => setChDraft({ ...chDraft, config: e.target.value })}
                placeholder='{"to": "desk@example.com"}'
                className="min-h-20 border-border bg-background font-mono text-xs"
              />
              <p className="text-[10px] text-muted-foreground/60">
                Leave empty during beta — delivery is simulated and lands in the outbox.
              </p>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setChannelOpen(false)} className="border-border bg-card">
              Cancel
            </Button>
            <Button onClick={addChannel} disabled={creatingChannel} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              {creatingChannel ? "Adding…" : "Add channel"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
