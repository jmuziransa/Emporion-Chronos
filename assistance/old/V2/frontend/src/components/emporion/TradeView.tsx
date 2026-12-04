"use client";

import { useEffect, useState } from "react";
import { api, fmtNum } from "@/lib/api";
import type { BrokerAccount, Order, Position } from "@/lib/types";
import { SideTag, ProfitCell, StatusBadge, EmptyState, SkeletonRows } from "./bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { toast } from "sonner";
import { ArrowDownUp, Pencil, Send, Split, X, TrendingUp, Layers } from "lucide-react";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";

const SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "BTCUSD", "US30", "NAS100"];

export function TradeView() {
  const [accounts, setAccounts] = useState<BrokerAccount[]>([]);
  const [positions, setPositions] = useState<Position[] | null>(null);
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [accountId, setAccountId] = useState("");
  const [symbol, setSymbol] = useState("EURUSD");
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [orderType, setOrderType] = useState("market");
  const [volume, setVolume] = useState("0.10");
  const [price, setPrice] = useState("");
  const [sl, setSl] = useState("");
  const [tp, setTp] = useState("");
  const [busy, setBusy] = useState(false);
  const [modifyPos, setModifyPos] = useState<Position | null>(null);
  const [modSl, setModSl] = useState("");
  const [modTp, setModTp] = useState("");
  const [useTwap, setUseTwap] = useState(false);
  const [twapSlices, setTwapSlices] = useState("4");
  const [twapWindow, setTwapWindow] = useState("60");
  const [attachTrailing, setAttachTrailing] = useState(false);
  const [attachLadder, setAttachLadder] = useState(false);
  const [partialPos, setPartialPos] = useState<Position | null>(null);
  const [partialVol, setPartialVol] = useState("");

  const load = async () => {
    const [ac, ps, od] = await Promise.all([
      api.get<{ accounts: BrokerAccount[] }>("accounts"),
      api.get<{ positions: Position[] }>("positions"),
      api.get<{ orders: Order[] }>("orders?limit=50"),
    ]);
    if (ac.ok) {
      setAccounts(ac.data.accounts);
      if (!accountId && ac.data.accounts.length) setAccountId(ac.data.accounts[0].id);
    }
    if (ps.ok) setPositions(ps.data.positions);
    if (od.ok) setOrders(od.data.orders);
  };
  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    const t = setInterval(load, 4000);
    return () => {
      clearTimeout(initial);
      clearInterval(t);
    };
  }, [accountId]);

  const place = async () => {
    if (!accountId) {
      toast.error("Bind an account first");
      return;
    }
    setBusy(true);
    const coid = `ui-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    const body: Record<string, unknown> = {
      account_id: accountId,
      symbol,
      side,
      order_type: orderType,
      volume: parseFloat(volume) || 0.1,
      price: orderType === "market" ? null : parseFloat(price) || null,
      sl: sl ? parseFloat(sl) : null,
      tp: tp ? parseFloat(tp) : null,
      client_order_id: coid,
      execution: useTwap
        ? { mode: "twap", slices: parseInt(twapSlices) || 4, window_sec: parseFloat(twapWindow) || 60 }
        : {},
      trailing: attachTrailing ? { trail_start_pips: 15, distance_pips: 10, step_pips: 2 } : {},
      tp_ladder: attachLadder
        ? [
            { tp_pips: 20, close_pct: 40 },
            { tp_pips: 40, close_pct: 30 },
            { tp_pips: 60, close_pct: 30 },
          ]
        : [],
    };
    const res = await api.post<{ order?: Order; risk_blocked?: boolean; risk?: { detail: string }; duplicate?: boolean; detail?: string; smart_order_id?: string; twap?: boolean }>(
      "trading/intents",
      body
    );
    setBusy(false);
    if (res.ok) {
      const d = res.data as { risk_blocked?: boolean; risk?: { detail: string }; order?: Order; duplicate?: boolean; twap?: boolean; smart_order_id?: string };
      if (d.risk_blocked) {
        toast.error(`Blocked by risk engine — ${d.risk?.detail || "risk limits"}`);
      } else if (d.twap) {
        toast.success(`TWAP schedule created — ${twapSlices} slices over ${twapWindow}s`);
      } else if (d.duplicate) {
        toast.info("Duplicate order — already placed (idempotency)");
      } else {
        const extras = [
          attachTrailing ? "trailing" : null,
          attachLadder ? "TP ladder" : null,
        ].filter(Boolean);
        toast.success(
          `${side.toUpperCase()} ${volume} ${symbol} submitted${extras.length ? ` (+${extras.join(" + ")})` : ""}`
        );
      }
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Order failed");
    }
  };

  const closePos = async (p: Position, partial?: boolean) => {
    let vol: number | undefined;
    if (partial) {
      setPartialPos(p);
      setPartialVol(String(p.volume / 2));
      return;
    }
    const res = await api.post(`positions/${p.id}/close`, {});
    if (res.ok) {
      toast.success("Position closed");
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Close failed");
    }
  };

  const savePartial = async () => {
    if (!partialPos) return;
    const vol = parseFloat(partialVol);
    if (!vol || vol <= 0 || vol >= partialPos.volume) {
      toast.error(`Volume must be between 0 and ${partialPos.volume}`);
      return;
    }
    const res = await api.post(`positions/${partialPos.id}/close`, { volume: vol });
    if (res.ok) {
      toast.success(`Partially closed ${vol} of ${partialPos.volume} lots`);
      setPartialPos(null);
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Partial close failed");
    }
  };

  const attachSmart = async (p: Position, kind: "trailing_stop" | "tp_ladder") => {
    const config =
      kind === "trailing_stop"
        ? { trail_start_pips: 15, distance_pips: 10, step_pips: 2 }
        : [{ tp_pips: 20, close_pct: 50 }, { tp_pips: 40, close_pct: 50 }];
    const res = await api.post("smart-orders", { position_id: p.id, kind, config });
    if (res.ok) {
      toast.success(kind === "trailing_stop" ? "Trailing stop attached" : "TP ladder attached");
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Attach failed");
    }
  };

  const reversePos = async (p: Position) => {
    const res = await api.post(`positions/${p.id}/reverse`);
    if (res.ok) {
      toast.success("Position reversed");
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Reverse failed");
    }
  };

  const saveModify = async () => {
    if (!modifyPos) return;
    const res = await api.post(`positions/${modifyPos.id}/modify`, {
      sl: modSl ? parseFloat(modSl) : null,
      tp: modTp ? parseFloat(modTp) : null,
    });
    if (res.ok) {
      toast.success("SL/TP updated");
      setModifyPos(null);
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Modify failed");
    }
  };

  const accLabel = (id: string) => accounts.find((a) => a.id === id)?.label || id.slice(0, 8);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Trade Terminal</h2>
        <p className="text-sm text-muted-foreground">
          Manual orders with idempotency keys — or let your copiers mirror them everywhere.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* order ticket */}
        <div className="rounded-xl border border-border bg-card/60 p-5">
          <h3 className="mb-4 text-sm font-semibold text-foreground/90">Order Ticket</h3>
          <div className="space-y-4">
            <div className="space-y-2">
              <Label className="text-foreground/80">Account</Label>
              <Select value={accountId} onValueChange={setAccountId}>
                <SelectTrigger className="border-border bg-card">
                  <SelectValue placeholder="Choose account…" />
                </SelectTrigger>
                <SelectContent className="border-border bg-background">
                  {accounts.map((a) => (
                    <SelectItem key={a.id} value={a.id}>
                      {a.label} ({fmtNum(a.equity, 0)})
                    </SelectItem>
                  ))}
                  {accounts.length === 0 && <SelectItem value="none" disabled>No accounts</SelectItem>}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label className="text-foreground/80">Symbol</Label>
              <Select value={symbol} onValueChange={setSymbol}>
                <SelectTrigger className="border-border bg-card">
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
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={() => setSide("buy")}
                className={`rounded-lg border py-2.5 text-sm font-bold uppercase transition ${
                  side === "buy"
                    ? "border-emerald-500 bg-up-soft text-up"
                    : "border-border bg-card text-muted-foreground hover:text-foreground/80"
                }`}
              >
                Buy
              </button>
              <button
                onClick={() => setSide("sell")}
                className={`rounded-lg border py-2.5 text-sm font-bold uppercase transition ${
                  side === "sell"
                    ? "border-red-500 bg-down-soft text-down"
                    : "border-border bg-card text-muted-foreground hover:text-foreground/80"
                }`}
              >
                Sell
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <Label className="text-foreground/80">Type</Label>
                <Select value={orderType} onValueChange={setOrderType}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="market">Market</SelectItem>
                    <SelectItem value="limit">Limit</SelectItem>
                    <SelectItem value="stop">Stop</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Volume (lots)</Label>
                <Input className="border-border bg-card" type="number" step="0.01" value={volume} onChange={(e) => setVolume(e.target.value)} />
              </div>
            </div>
            {orderType !== "market" && (
              <div className="space-y-2">
                <Label className="text-foreground/80">Price</Label>
                <Input className="border-border bg-card" type="number" step="0.00001" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="0.00" />
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <Label className="text-foreground/80">Stop-Loss</Label>
                <Input className="border-border bg-card" type="number" step="0.00001" value={sl} onChange={(e) => setSl(e.target.value)} placeholder="optional" />
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Take-Profit</Label>
                <Input className="border-border bg-card" type="number" step="0.00001" value={tp} onChange={(e) => setTp(e.target.value)} placeholder="optional" />
              </div>
            </div>
            <div className="space-y-3 rounded-lg border border-border bg-card/40 p-3">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                <Split className="h-3.5 w-3.5" /> Smart execution
              </div>
              <div className="flex items-center justify-between text-sm">
                <span className="text-foreground/80">TWAP — slice entry ({twapSlices} × over {twapWindow}s)</span>
                <Switch checked={useTwap} onCheckedChange={setUseTwap} />
              </div>
              {useTwap && (
                <div className="grid grid-cols-2 gap-2">
                  <div className="space-y-1">
                    <Label className="text-xs text-muted-foreground">Slices</Label>
                    <Input className="h-8 border-border bg-card" type="number" value={twapSlices} onChange={(e) => setTwapSlices(e.target.value)} />
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs text-muted-foreground">Window (s)</Label>
                    <Input className="h-8 border-border bg-card" type="number" value={twapWindow} onChange={(e) => setTwapWindow(e.target.value)} />
                  </div>
                </div>
              )}
              <div className="flex items-center justify-between text-sm">
                <span className="text-foreground/80">Trailing stop (15p / 10p / 2p)</span>
                <Switch checked={attachTrailing} onCheckedChange={setAttachTrailing} />
              </div>
              <div className="flex items-center justify-between text-sm">
                <span className="text-foreground/80">TP ladder (20 / 40 / 60 pips)</span>
                <Switch checked={attachLadder} onCheckedChange={setAttachLadder} />
              </div>
            </div>
            <Button onClick={place} disabled={busy} className="w-full bg-amber-500 font-semibold text-zinc-950 hover:bg-primary">
              <Send className="mr-1 h-4 w-4" /> {busy ? "Sending…" : `Send ${side.toUpperCase()} ${symbol}`}
            </Button>
          </div>
        </div>

        {/* positions + orders */}
        <div className="space-y-6 lg:col-span-2">
          <Tabs defaultValue="positions">
            <TabsList className="bg-card">
              <TabsTrigger value="positions" className="data-[state=active]:bg-warn-soft data-[state=active]:text-warn">
                Open Positions ({positions?.length ?? 0})
              </TabsTrigger>
              <TabsTrigger value="orders" className="data-[state=active]:bg-warn-soft data-[state=active]:text-warn">
                Order History
              </TabsTrigger>
            </TabsList>

            <TabsContent value="positions" className="mt-3">
              <div className="overflow-hidden rounded-xl border border-border">
                {positions === null ? (
                  <div className="bg-card/60 p-4">
                    <SkeletonRows rows={3} />
                  </div>
                ) : positions.length === 0 ? (
                  <div className="bg-card/60 p-4">
                    <EmptyState title="No open positions" hint="Use the ticket or let a copier trade for you" />
                  </div>
                ) : (
                  <table className="w-full bg-card/60 text-sm">
                    <thead>
                      <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                        <th className="px-3 py-2.5">Symbol</th>
                        <th className="px-3 py-2.5">Side</th>
                        <th className="px-3 py-2.5">Volume</th>
                        <th className="px-3 py-2.5">Open</th>
                        <th className="px-3 py-2.5">SL / TP</th>
                        <th className="px-3 py-2.5 text-right">P/L</th>
                        <th className="px-3 py-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {positions.map((p) => (
                        <tr key={p.id} className="text-foreground/80">
                          <td className="px-3 py-2.5">
                            <div className="font-medium text-foreground">{p.symbol}</div>
                            <div className="text-[10px] text-muted-foreground">{accLabel(p.account_id)}{p.source === "copier" && " · copied"}</div>
                          </td>
                          <td className="px-3 py-2.5"><SideTag side={p.side} /></td>
                          <td className="px-3 py-2.5 font-mono">{fmtNum(p.volume)}</td>
                          <td className="px-3 py-2.5 font-mono">{fmtNum(p.open_price, 5)}</td>
                          <td className="px-3 py-2.5 font-mono text-xs">
                            <div>{p.sl ?? "—"}</div>
                            <div>{p.tp ?? "—"}</div>
                          </td>
                          <td className="px-3 py-2.5 text-right"><ProfitCell value={p.profit} /></td>
                          <td className="px-3 py-2.5">
                            <div className="flex justify-end gap-1">
                              <Button size="icon" variant="ghost" className="h-7 w-7 text-muted-foreground hover:text-warn" title="Modify SL/TP"
                                onClick={() => { setModifyPos(p); setModSl(String(p.sl ?? "")); setModTp(String(p.tp ?? "")); }}>
                                <Pencil className="h-3.5 w-3.5" />
                              </Button>
                              <Button size="icon" variant="ghost" className="h-7 w-7 text-muted-foreground hover:text-warn" title="Attach trailing stop"
                                onClick={() => attachSmart(p, "trailing_stop")}>
                                <TrendingUp className="h-3.5 w-3.5" />
                              </Button>
                              <Button size="icon" variant="ghost" className="h-7 w-7 text-muted-foreground hover:text-warn" title="Attach TP ladder (partial closes)"
                                onClick={() => attachSmart(p, "tp_ladder")}>
                                <Layers className="h-3.5 w-3.5" />
                              </Button>
                              <Button size="icon" variant="ghost" className="h-7 w-7 text-muted-foreground hover:text-warn" title="Partial close"
                                onClick={() => closePos(p, true)}>
                                <span className="text-xs font-bold">½</span>
                              </Button>
                              <Button size="icon" variant="ghost" className="h-7 w-7 text-muted-foreground hover:text-down" title="Close"
                                onClick={() => closePos(p)}>
                                <X className="h-3.5 w-3.5" />
                              </Button>
                              <Button size="icon" variant="ghost" className="h-7 w-7 text-muted-foreground hover:text-warn" title="Reverse"
                                onClick={() => reversePos(p)}>
                                <ArrowDownUp className="h-3.5 w-3.5" />
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </TabsContent>

            <TabsContent value="orders" className="mt-3">
              <div className="max-h-96 overflow-y-auto rounded-xl border border-border">
                {orders === null ? (
                  <div className="bg-card/60 p-4">
                    <SkeletonRows rows={4} />
                  </div>
                ) : orders.length === 0 ? (
                  <div className="bg-card/60 p-4">
                    <EmptyState title="No orders yet" />
                  </div>
                ) : (
                  <table className="w-full bg-card/60 text-sm">
                    <thead className="sticky top-0 bg-card">
                      <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                        <th className="px-3 py-2.5">Time</th>
                        <th className="px-3 py-2.5">Symbol</th>
                        <th className="px-3 py-2.5">Side</th>
                        <th className="px-3 py-2.5">Volume</th>
                        <th className="px-3 py-2.5">Status</th>
                        <th className="px-3 py-2.5">Source</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {orders.map((o) => (
                        <tr key={o.id} className="text-foreground/80">
                          <td className="px-3 py-2 font-mono text-xs text-muted-foreground">
                            {new Date(o.created_at).toLocaleTimeString()}
                          </td>
                          <td className="px-3 py-2 font-medium text-foreground">{o.symbol}</td>
                          <td className="px-3 py-2"><SideTag side={o.side} /></td>
                          <td className="px-3 py-2 font-mono">{fmtNum(o.volume)}</td>
                          <td className="px-3 py-2">
                            <div className="flex items-center gap-1">
                              <StatusBadge status={o.status} />
                              {o.reason && <span className="max-w-40 truncate text-[10px] text-muted-foreground" title={o.reason}>{o.reason}</span>}
                            </div>
                          </td>
                          <td className="px-3 py-2 text-xs text-muted-foreground">{o.source}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </TabsContent>
          </Tabs>
        </div>
      </div>

      <Dialog open={!!modifyPos} onOpenChange={(o) => !o && setModifyPos(null)}>
        <DialogContent className="border-border bg-background sm:max-w-sm">
          <DialogHeader>
            <DialogTitle className="text-foreground">
              Modify {modifyPos?.symbol} — SL / TP
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-2">
              <Label className="text-foreground/80">Stop-Loss</Label>
              <Input className="border-border bg-card" type="number" step="0.00001" value={modSl} onChange={(e) => setModSl(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label className="text-foreground/80">Take-Profit</Label>
              <Input className="border-border bg-card" type="number" step="0.00001" value={modTp} onChange={(e) => setModTp(e.target.value)} />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" className="border-border" onClick={() => setModifyPos(null)}>Cancel</Button>
            <Button onClick={saveModify} className="bg-amber-500 text-zinc-950 hover:bg-primary">Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!partialPos} onOpenChange={(o) => !o && setPartialPos(null)}>
        <DialogContent className="border-border bg-background sm:max-w-sm">
          <DialogHeader>
            <DialogTitle className="text-foreground">
              Partial close — {partialPos?.symbol} ({partialPos?.volume} lots)
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-2">
              <Label className="text-foreground/80">Volume to close (lots)</Label>
              <Input
                className="border-border bg-card"
                type="number"
                step="0.01"
                value={partialVol}
                onChange={(e) => setPartialVol(e.target.value)}
              />
            </div>
            {partialPos && (
              <div className="flex gap-2">
                {[0.25, 0.5, 0.75].map((f) => (
                  <Button
                    key={f}
                    size="sm"
                    variant="outline"
                    className="flex-1 border-border text-xs"
                    onClick={() => setPartialVol(String(Math.round(partialPos.volume * f * 100) / 100))}
                  >
                    {f * 100}%
                  </Button>
                ))}
              </div>
            )}
            <p className="text-xs text-muted-foreground">
              Partial closes on a leader account propagate proportionally to all followers.
            </p>
          </div>
          <DialogFooter>
            <Button variant="outline" className="border-border" onClick={() => setPartialPos(null)}>Cancel</Button>
            <Button onClick={savePartial} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              Close partial
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
