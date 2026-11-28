"use client";

import { useEffect, useState } from "react";
import { api, fmtMoney } from "@/lib/api";
import type { BrokerAccount } from "@/lib/types";
import { PlatformBadge, StatusBadge, EmptyState, SkeletonRows } from "./bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
  DialogDescription,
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
import { toast } from "sonner";
import { Plus, RefreshCw, Trash2, Unplug } from "lucide-react";

const PLATFORM_FIELDS: Record<
  string,
  Array<{ key: string; label: string; placeholder?: string; type?: string }>
> = {
  paper: [{ key: "starting_balance", label: "Starting Balance (USD)", placeholder: "10000", type: "number" }],
  mt5: [
    { key: "base_url", label: "Bridge server URL", placeholder: "http://localhost:8888" },
    { key: "broker", label: "Broker key", placeholder: "roboforex" },
    { key: "account", label: "Account key", placeholder: "main" },
    { key: "token", label: "API token", placeholder: "bearer token" },
  ],
  tradelocker: [
    { key: "env", label: "Environment", placeholder: "prod" },
    { key: "login", label: "Login", placeholder: "123456" },
    { key: "password", label: "Password", type: "password" },
    { key: "server", label: "Server", placeholder: "TradeLocker-Demo" },
    { key: "accNum", label: "Account number", placeholder: "1234567" },
  ],
  matchtrader: [{ key: "token", label: "API token", placeholder: "Bearer token from back-office" }],
};

export function AccountsView() {
  const [accounts, setAccounts] = useState<BrokerAccount[] | null>(null);
  const [open, setOpen] = useState(false);
  const [platform, setPlatform] = useState<string>("paper");
  const [label, setLabel] = useState("");
  const [creds, setCreds] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const res = await api.get<{ accounts: BrokerAccount[] }>("accounts");
    if (res.ok) setAccounts(res.data.accounts);
  };
  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    return () => clearTimeout(initial);
  }, []);

  const bind = async () => {
    setBusy(true);
    const res = await api.post<{ account?: BrokerAccount; detail?: string }>("accounts", {
      platform,
      label: label || `${platform} account`,
      credentials: creds,
    });
    setBusy(false);
    if (res.ok && res.data.account) {
      toast.success(`Account "${res.data.account.label}" bound`);
      setOpen(false);
      setLabel("");
      setCreds({});
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Bind failed");
    }
  };

  const sync = async (id: string) => {
    const res = await api.post<{ balance: number; equity: number }>(`accounts/${id}/sync`);
    if (res.ok) {
      toast.success(`Synced — equity ${fmtMoney(res.data.equity)}`);
      load();
    }
  };

  const remove = async (id: string) => {
    const res = await api.del<{ detail?: string }>(`accounts/${id}`);
    if (res.ok) {
      toast.success("Account removed");
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Delete failed");
    }
  };

  const fields = PLATFORM_FIELDS[platform] || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Trading Accounts</h2>
          <p className="text-sm text-muted-foreground">
            Broker credentials are encrypted at rest (Fernet) and never returned by the API.
          </p>
        </div>
        <Button onClick={() => setOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
          <Plus className="mr-1 h-4 w-4" /> Bind Account
        </Button>
      </div>

      {accounts === null ? (
        <SkeletonRows rows={3} />
      ) : accounts.length === 0 ? (
        <EmptyState title="No accounts bound" hint="Bind a paper account to explore the platform risk-free" />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {accounts.map((a) => (
            <div key={a.id} className="rounded-xl border border-border bg-card/60 p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-semibold text-foreground">{a.label}</div>
                  <div className="mt-1 flex items-center gap-2">
                    <PlatformBadge platform={a.platform} />
                    <StatusBadge status={a.status} />
                  </div>
                </div>
                <div className="flex gap-1">
                  <Button size="icon" variant="ghost" className="h-8 w-8 text-muted-foreground hover:text-warn" onClick={() => sync(a.id)} title="Sync">
                    <RefreshCw className="h-4 w-4" />
                  </Button>
                  <Button size="icon" variant="ghost" className="h-8 w-8 text-muted-foreground hover:text-down" onClick={() => remove(a.id)} title="Unbind">
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3">
                <div>
                  <div className="text-xs text-muted-foreground">Balance</div>
                  <div className="font-mono text-lg text-foreground">{fmtMoney(a.balance, a.currency)}</div>
                </div>
                <div>
                  <div className="text-xs text-muted-foreground">Equity</div>
                  <div className="font-mono text-lg text-foreground">{fmtMoney(a.equity, a.currency)}</div>
                </div>
              </div>
              <div className="mt-3 text-xs text-muted-foreground/60">
                {a.login_ref ? `login ${a.login_ref} · ` : ""}synced {a.last_synced_at ? new Date(a.last_synced_at).toLocaleString() : "never"}
              </div>
            </div>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="border-border bg-background sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-foreground">Bind Trading Account</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              Connect a broker account. Paper accounts simulate fills instantly — perfect for testing.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label className="text-foreground/80">Platform</Label>
                <Select value={platform} onValueChange={setPlatform}>
                  <SelectTrigger className="border-border bg-card">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-background">
                    <SelectItem value="paper">Paper (simulated)</SelectItem>
                    <SelectItem value="mt5">MetaTrader 5</SelectItem>
                    <SelectItem value="tradelocker">TradeLocker</SelectItem>
                    <SelectItem value="matchtrader">Match-Trader</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label className="text-foreground/80">Label</Label>
                <Input
                  className="border-border bg-card"
                  placeholder="My account"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                />
              </div>
            </div>
            {fields.map((f) => (
              <div key={f.key} className="space-y-2">
                <Label className="text-foreground/80">{f.label}</Label>
                <Input
                  className="border-border bg-card"
                  type={f.type || "text"}
                  placeholder={f.placeholder}
                  value={creds[f.key] || ""}
                  onChange={(e) => setCreds({ ...creds, [f.key]: e.target.value })}
                />
              </div>
            ))}
            {platform === "mt5" && (
              <p className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3 text-xs text-warn/80">
                Runs a <span className="font-semibold">MetaTrader 5 bridge</span> with your MT5
                terminal in a Windows VM. If the URL is unreachable the account binds with status
                <span className="font-mono"> error</span> and can be synced later.
              </p>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" className="border-border" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={bind} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              {busy ? "Binding…" : "Bind Account"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
