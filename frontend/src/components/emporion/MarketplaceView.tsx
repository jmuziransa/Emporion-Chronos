"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, fmtNum } from "@/lib/api";
import { EmptyState, SkeletonRows, StatusBadge } from "./bits";
import { BetaBadge, Toolbar, itemsOf } from "./v3/shared";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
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
import { BadgeCheck, Medal, Plus, Sparkles, Store, Trophy, Users, XCircle } from "lucide-react";

/* ------------------------------------------------------------------- types */

interface ListingStats {
  win_rate?: number | null;
  sharpe?: number | null;
  max_dd?: number | null;
  months?: number | null;
}

interface Listing {
  id: string;
  title: string;
  description: string;
  kind: string;
  price_monthly: number;
  verified: boolean;
  stats: ListingStats | null;
  active: boolean;
  created_at: string;
}

interface LeaderRow {
  listing_id?: string;
  id?: string;
  title: string;
  kind: string;
  roi: number | null;
  sharpe: number | null;
  sortino: number | null;
  max_dd: number | null;
  profit_factor: number | null;
  months: number | null;
  verified: boolean;
  subscribers?: number | null;
}

interface Subscription {
  id: string;
  listing_id: string;
  title?: string;
  listing_title?: string;
  kind?: string;
  listing_kind?: string;
  status?: string;
  created_at?: string;
}

/* ----------------------------------------------------------------- helpers */

const KIND_TONE: Record<string, string> = {
  strategy: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  signal: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  agent: "border-violet-500/30 bg-violet-500/10 text-violet-300",
  copier: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  dataset: "border-zinc-600 bg-zinc-800 text-zinc-300",
};

function KindBadge({ kind }: { kind: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        KIND_TONE[kind] ?? "border-zinc-600 bg-zinc-800 text-zinc-300"
      }`}
    >
      {kind}
    </span>
  );
}

function NumCell({ value, digits = 2, signed = false }: { value: number | null | undefined; digits?: number; signed?: boolean }) {
  const v = Number(value ?? 0);
  return (
    <span className="font-mono tabular-nums text-zinc-300">
      {signed && v > 0 ? "+" : ""}
      {fmtNum(v, digits)}
    </span>
  );
}

function StatMini({ label, value }: { label: string; value: string }) {
  return (
    <div className="text-center">
      <div className="font-mono text-sm text-zinc-200">{value}</div>
      <div className="text-[10px] uppercase tracking-wide text-zinc-600">{label}</div>
    </div>
  );
}

const MEDAL_COLORS = ["text-amber-400", "text-zinc-300", "text-amber-700"];

/* ------------------------------------------------------------------- view */

export function MarketplaceView() {
  const [listings, setListings] = useState<Listing[] | null>(null);
  const [leaders, setLeaders] = useState<LeaderRow[] | null>(null);
  const [subs, setSubs] = useState<Subscription[] | null>(null);
  const [subscribing, setSubscribing] = useState<Listing | null>(null);
  const [busy, setBusy] = useState(false);

  // create dialog
  const [createOpen, setCreateOpen] = useState(false);
  const [draft, setDraft] = useState({ title: "", description: "", kind: "strategy", ref_id: "" });
  const [creating, setCreating] = useState(false);

  const load = async () => {
    const [l, lb, s] = await Promise.all([
      api.get<Listing[] | { [k: string]: unknown }>("api/v1/marketplace/listings"),
      api.get<LeaderRow[] | { [k: string]: unknown }>("api/v1/marketplace/leaderboard"),
      api.get<Subscription[] | { [k: string]: unknown }>("api/v1/marketplace/subscriptions"),
    ]);
    if (l.ok) setListings(itemsOf(l.data, "listings"));
    else setListings([]);
    if (lb.ok) setLeaders(itemsOf(lb.data, "entries", "leaderboard", "items"));
    else setLeaders([]);
    if (s.ok) setSubs(itemsOf(s.data, "subscriptions"));
    else setSubs([]);
  };

  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    return () => clearTimeout(initial);
  }, []);

  const subscribedIds = new Set((subs ?? []).map((s) => s.listing_id));

  const doSubscribe = async () => {
    if (!subscribing) return;
    const target = subscribing;
    setSubscribing(null);
    setBusy(true);
    const res = await api.post(`api/v1/marketplace/listings/${target.id}/subscribe`);
    setBusy(false);
    if (res.ok) {
      toast.success(`Subscribed to “${target.title}” — $0.00 / month (beta)`);
      load();
    } else {
      toast.error("Subscribe failed — marketplace engine may be warming up");
    }
  };

  const doUnsubscribe = async (s: Subscription) => {
    setBusy(true);
    const res = await api.post(`api/v1/marketplace/listings/${s.listing_id}/unsubscribe`);
    setBusy(false);
    if (res.ok) {
      toast.success("Subscription cancelled");
      load();
    } else {
      toast.error("Unsubscribe failed");
    }
  };

  const doCreate = async () => {
    if (!draft.title.trim()) {
      toast.error("Title is required");
      return;
    }
    setCreating(true);
    const res = await api.post("api/v1/marketplace/listings", {
      title: draft.title.trim(),
      description: draft.description.trim(),
      kind: draft.kind,
      ref_id: draft.ref_id.trim() || undefined,
    });
    setCreating(false);
    if (res.ok) {
      toast.success("Listing published — $0.00 / month (beta)");
      setCreateOpen(false);
      setDraft({ title: "", description: "", kind: "strategy", ref_id: "" });
      load();
    } else {
      toast.error("Create failed — marketplace engine may be warming up");
    }
  };

  const sortedLeaders = [...(leaders ?? [])].sort((a, b) => Number(b.sharpe ?? 0) - Number(a.sharpe ?? 0));

  return (
    <div className="space-y-6">
      <Toolbar title="Marketplace" subtitle="Share and subscribe to strategies, signal feeds and agents.">
        <Badge variant="outline" className="border-amber-500/30 text-amber-400">
          <Store className="mr-1 h-3 w-3" /> Beta — everything free
        </Badge>
      </Toolbar>

      <Tabs defaultValue="browse">
        <TabsList className="border border-zinc-800 bg-zinc-950">
          <TabsTrigger value="browse">Browse</TabsTrigger>
          <TabsTrigger value="leaderboard">Leaderboard</TabsTrigger>
          <TabsTrigger value="mine">My Listings</TabsTrigger>
          <TabsTrigger value="subs">Subscriptions</TabsTrigger>
        </TabsList>

        {/* ---------------------------------------------------------- browse */}
        <TabsContent value="browse" className="mt-4">
          {listings === null ? (
            <SkeletonRows rows={4} />
          ) : listings.length === 0 ? (
            <EmptyState title="No listings yet" hint="Be the first — publish a strategy from “My Listings”" />
          ) : (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {listings.map((l) => (
                <div key={l.id} className="flex flex-col rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-zinc-100">{l.title}</span>
                      {l.verified && <BadgeCheck className="h-4 w-4 text-amber-400" aria-label="verified" />}
                    </div>
                    <KindBadge kind={l.kind} />
                  </div>
                  <p className="mb-4 line-clamp-2 min-h-8 text-xs text-zinc-500">{l.description || "—"}</p>
                  <div className="mb-4 grid grid-cols-4 gap-1 rounded-lg border border-zinc-800/60 bg-zinc-950 py-2">
                    <StatMini label="Win" value={l.stats?.win_rate != null ? `${fmtNum(l.stats.win_rate, 1)}%` : "—"} />
                    <StatMini label="Sharpe" value={l.stats?.sharpe != null ? fmtNum(l.stats.sharpe, 2) : "—"} />
                    <StatMini label="MaxDD" value={l.stats?.max_dd != null ? `${fmtNum(l.stats.max_dd, 1)}%` : "—"} />
                    <StatMini label="Track" value={l.stats?.months != null ? `${fmtNum(l.stats.months, 0)}mo` : "—"} />
                  </div>
                  <div className="mt-auto flex items-center justify-between">
                    <div>
                      <span className="font-mono text-sm font-semibold text-emerald-400">$0.00</span>
                      <span className="text-xs text-zinc-500"> / month</span>{" "}
                      <BetaBadge>beta</BetaBadge>
                    </div>
                    {subscribedIds.has(l.id) ? (
                      <Badge className="border border-emerald-500/30 bg-emerald-500/10 text-emerald-400" variant="outline">
                        Subscribed
                      </Badge>
                    ) : (
                      <Button
                        size="sm"
                        onClick={() => setSubscribing(l)}
                        disabled={busy}
                        className="bg-amber-500 text-zinc-950 hover:bg-amber-400"
                      >
                        Subscribe
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </TabsContent>

        {/* ----------------------------------------------------- leaderboard */}
        <TabsContent value="leaderboard" className="mt-4">
          {leaders === null ? (
            <SkeletonRows rows={5} />
          ) : sortedLeaders.length === 0 ? (
            <EmptyState title="Leaderboard is empty" hint="Rankings build as listings accumulate track record" />
          ) : (
            <div className="overflow-hidden rounded-xl border border-zinc-800">
              <div className="overflow-x-auto bg-zinc-900/60">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wide text-zinc-500">
                      <th className="px-3 py-2.5">#</th>
                      <th className="px-3 py-2.5">Listing</th>
                      <th className="px-3 py-2.5 text-right">ROI</th>
                      <th className="px-3 py-2.5 text-right">Sharpe</th>
                      <th className="px-3 py-2.5 text-right">Sortino</th>
                      <th className="px-3 py-2.5 text-right">Max DD</th>
                      <th className="px-3 py-2.5 text-right">PF</th>
                      <th className="px-3 py-2.5 text-right">Months</th>
                      <th className="px-3 py-2.5 text-right">Subs</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/60">
                    {sortedLeaders.map((r, i) => (
                      <tr key={(r.listing_id ?? r.id) ?? i} className="text-zinc-300">
                        <td className="px-3 py-2.5">
                          {i < 3 ? (
                            <Medal className={`h-4 w-4 ${MEDAL_COLORS[i]}`} />
                          ) : (
                            <span className="font-mono text-xs text-zinc-500">{i + 1}</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-zinc-100">{r.title}</span>
                            {r.verified && <BadgeCheck className="h-3.5 w-3.5 text-amber-400" />}
                            <KindBadge kind={r.kind} />
                          </div>
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <span className={`font-mono tabular-nums ${Number(r.roi ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {Number(r.roi ?? 0) > 0 ? "+" : ""}
                            {fmtNum(r.roi, 1)}%
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <NumCell value={r.sharpe} />
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <NumCell value={r.sortino} />
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono text-red-400">{fmtNum(r.max_dd, 1)}%</td>
                        <td className="px-3 py-2.5 text-right">
                          <NumCell value={r.profit_factor} />
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <NumCell value={r.months} digits={0} />
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <span className="inline-flex items-center gap-1 font-mono text-xs text-zinc-400">
                            <Users className="h-3 w-3" /> {fmtNum(r.subscribers ?? 0, 0)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </TabsContent>

        {/* ------------------------------------------------------ my listings */}
        <TabsContent value="mine" className="mt-4 space-y-4">
          <div className="flex justify-end">
            <Button onClick={() => setCreateOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
              <Plus className="mr-2 h-4 w-4" /> New listing
            </Button>
          </div>
          {listings === null ? (
            <SkeletonRows rows={3} />
          ) : listings.length === 0 ? (
            <EmptyState title="You have no listings" hint="Publish a strategy, signal feed or agent — free during beta" />
          ) : (
            <div className="overflow-hidden rounded-xl border border-zinc-800">
              <div className="overflow-x-auto bg-zinc-900/60">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wide text-zinc-500">
                      <th className="px-3 py-2.5">Title</th>
                      <th className="px-3 py-2.5">Kind</th>
                      <th className="px-3 py-2.5">Price</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/60">
                    {listings.map((l) => (
                      <tr key={l.id} className="text-zinc-300">
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-zinc-100">{l.title}</span>
                            {l.verified && <BadgeCheck className="h-3.5 w-3.5 text-amber-400" />}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <KindBadge kind={l.kind} />
                        </td>
                        <td className="px-3 py-2.5 font-mono text-emerald-400">$0.00 / mo</td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={l.active ? "active" : "paused"} />
                        </td>
                        <td className="px-3 py-2.5 text-xs text-zinc-500">
                          {l.created_at ? new Date(l.created_at).toLocaleDateString() : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </TabsContent>

        {/* ---------------------------------------------------- subscriptions */}
        <TabsContent value="subs" className="mt-4">
          {subs === null ? (
            <SkeletonRows rows={3} />
          ) : subs.length === 0 ? (
            <EmptyState title="No subscriptions" hint="Subscribe to any listing for $0.00 / month during beta" />
          ) : (
            <div className="space-y-2">
              {subs.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/60 px-4 py-3"
                >
                  <div>
                    <div className="flex items-center gap-2 text-sm font-medium text-zinc-100">
                      {s.title ?? s.listing_title ?? s.listing_id}
                      {(s.kind ?? s.listing_kind) && <KindBadge kind={(s.kind ?? s.listing_kind) as string} />}
                    </div>
                    <div className="text-xs text-zinc-500">
                      $0.00 / month (beta)
                      {s.created_at ? ` · since ${new Date(s.created_at).toLocaleDateString()}` : ""}
                    </div>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => doUnsubscribe(s)}
                    className="border-zinc-800 bg-zinc-900 text-red-400 hover:bg-zinc-800 hover:text-red-300"
                  >
                    <XCircle className="mr-1 h-3.5 w-3.5" /> Cancel
                  </Button>
                </div>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* subscribe confirm */}
      <AlertDialog open={subscribing !== null} onOpenChange={(o) => !o && setSubscribing(null)}>
        <AlertDialogContent className="border-zinc-800 bg-zinc-950">
          <AlertDialogHeader>
            <AlertDialogTitle>Subscribe to “{subscribing?.title}”?</AlertDialogTitle>
            <AlertDialogDescription>
              Copy this listing&apos;s trades onto your accounts. Price during beta: $0.00 / month — no
              charge, cancel anytime.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-zinc-800 bg-zinc-900">Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={doSubscribe} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
              <Sparkles className="mr-1.5 h-3.5 w-3.5" /> Subscribe for $0.00
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* create listing dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="border-zinc-800 bg-zinc-950">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Trophy className="h-4 w-4 text-amber-400" /> New listing
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label className="text-xs text-zinc-400">Title</Label>
              <Input
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                placeholder="Golden Hour Momentum"
                className="border-zinc-800 bg-zinc-950 text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-zinc-400">Description</Label>
              <Textarea
                value={draft.description}
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                placeholder="What does it trade, on which symbols, risk profile…"
                className="min-h-20 border-zinc-800 bg-zinc-950 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label className="text-xs text-zinc-400">Kind</Label>
                <Select value={draft.kind} onValueChange={(v) => setDraft({ ...draft, kind: v })}>
                  <SelectTrigger className="border-zinc-800 bg-zinc-950 text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-zinc-800 bg-zinc-950">
                    {["strategy", "signal", "agent", "copier", "dataset"].map((k) => (
                      <SelectItem key={k} value={k} className="capitalize">
                        {k}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-zinc-400">Reference id</Label>
                <Input
                  value={draft.ref_id}
                  onChange={(e) => setDraft({ ...draft, ref_id: e.target.value })}
                  placeholder="strategy / agent id"
                  className="border-zinc-800 bg-zinc-950 font-mono text-sm"
                />
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCreateOpen(false)} className="border-zinc-800 bg-zinc-900">
              Cancel
            </Button>
            <Button onClick={doCreate} disabled={creating} className="bg-amber-500 text-zinc-950 hover:bg-amber-400">
              {creating ? "Publishing…" : "Publish — $0.00 / month"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
