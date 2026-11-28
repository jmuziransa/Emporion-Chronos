"use client";

import { useCallback, useEffect, useState } from "react";
import { api, fmtMoney } from "@/lib/api";
import type { BrokerAccount, GroupSummary, Group } from "@/lib/types";
import { EmptyState, PlatformBadge, SkeletonRows, StatusBadge } from "./bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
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
import { toast } from "sonner";
import { Crown, Plus, Trash2, UserPlus, Users } from "lucide-react";

export function GroupsView() {
  const [groups, setGroups] = useState<GroupSummary[] | null>(null);
  const [accounts, setAccounts] = useState<BrokerAccount[]>([]);
  const [detail, setDetail] = useState<Group | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [leaderId, setLeaderId] = useState("");
  const [addAccountId, setAddAccountId] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [g, a] = await Promise.all([
      api.get<{ groups: GroupSummary[] }>("groups"),
      api.get<{ accounts: BrokerAccount[] }>("accounts"),
    ]);
    if (g.ok) setGroups(g.data.groups);
    if (a.ok) setAccounts(a.data.accounts);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, [load]);

  const openDetail = async (id: string) => {
    const res = await api.get<{ group: Group }>(`groups/${id}`);
    if (res.ok) setDetail(res.data.group);
  };

  const create = async () => {
    if (!name.trim()) {
      toast.error("Group name required");
      return;
    }
    setBusy(true);
    const res = await api.post("groups", {
      name,
      description,
      leader_account_id: leaderId || null,
    });
    setBusy(false);
    if (res.ok) {
      toast.success("Group created — leader copier auto-synced");
      setCreateOpen(false);
      setName("");
      setDescription("");
      setLeaderId("");
      load();
    } else {
      toast.error("Create failed");
    }
  };

  const addMember = async () => {
    if (!detail || !addAccountId) return;
    const res = await api.post(`groups/${detail.id}/members`, { account_id: addAccountId });
    if (res.ok) {
      toast.success("Member added — group copier follows automatically");
      setAddOpen(false);
      setAddAccountId("");
      openDetail(detail.id);
      load();
    } else {
      const detail_msg = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail_msg === "string" ? detail_msg : "Add failed");
    }
  };

  const removeMember = async (accountId: string) => {
    if (!detail) return;
    const res = await api.del(`groups/${detail.id}/members/${accountId}`);
    if (res.ok) {
      openDetail(detail.id);
      load();
    } else {
      const detail_msg = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail_msg === "string" ? detail_msg : "Remove failed");
    }
  };

  const setLeader = async (accountId: string) => {
    if (!detail) return;
    const res = await api.post(`groups/${detail.id}/leader`, { account_id: accountId });
    if (res.ok) {
      toast.success("Leader set — group copier now follows this account");
      openDetail(detail.id);
      load();
    }
  };

  const deleteGroup = async (id: string) => {
    const res = await api.del(`groups/${id}`);
    if (res.ok) {
      toast.success("Group deleted");
      setDetail(null);
      load();
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Account Groups</h2>
          <p className="text-sm text-muted-foreground">
            Follow the leader: pick a leader account and every trade it opens — manual,
            strategy or TWAP — executes on all members.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
          <Plus className="mr-1 h-4 w-4" /> New Group
        </Button>
      </div>

      {groups === null ? (
        <SkeletonRows rows={3} />
      ) : groups.length === 0 ? (
        <EmptyState
          title="No groups yet"
          hint="Create a group, set a leader account, add members — the copier wires itself."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {groups.map((g) => (
            <div
              key={g.id}
              className="cursor-pointer rounded-xl border border-border bg-card/60 p-5 transition hover:border-amber-500/40"
              onClick={() => openDetail(g.id)}
            >
              <div className="mb-2 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Users className="h-4 w-4 text-warn" />
                  <span className="font-semibold">{g.name}</span>
                </div>
                <StatusBadge status={g.copier_status || g.status} />
              </div>
              <p className="mb-3 line-clamp-2 text-xs text-muted-foreground">{g.description || "—"}</p>
              <div className="space-y-1 text-xs text-muted-foreground">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Leader</span>
                  <span className="flex items-center gap-1 font-medium">
                    <Crown className="h-3 w-3 text-warn" /> {g.leader_label || "not set"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Members</span>
                  <span className="font-medium">{g.member_count}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Auto copier</span>
                  <span className="font-medium">{g.copier_id ? "synced" : "—"}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* create dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="border-border bg-background">
          <DialogHeader>
            <DialogTitle>New Account Group</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label>Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Alpha Desk" />
            </div>
            <div className="space-y-1.5">
              <Label>Description</Label>
              <Textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Leader trades, everyone follows"
                rows={2}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Leader account (optional — set later if you want)</Label>
              <Select value={leaderId} onValueChange={setLeaderId}>
                <SelectTrigger>
                  <SelectValue placeholder="Choose the leader" />
                </SelectTrigger>
                <SelectContent className="border-border bg-background">
                  {accounts.map((a) => (
                    <SelectItem key={a.id} value={a.id}>
                      {a.label} · {a.platform}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button onClick={create} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              Create Group
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* detail dialog */}
      <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
        <DialogContent className="max-w-2xl border-border bg-background">
          {detail && (
            <>
              <DialogHeader>
                <DialogTitle className="flex items-center gap-2">
                  <Users className="h-4 w-4 text-warn" /> {detail.name}
                </DialogTitle>
              </DialogHeader>
              <p className="text-xs text-muted-foreground">{detail.description || "—"}</p>

              {detail.leader && (
                <div className="rounded-lg border border-warn/30 bg-amber-500/5 p-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-sm font-semibold text-warn">
                      <Crown className="h-4 w-4" /> Leader · {detail.leader.label}
                    </div>
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <PlatformBadge platform={detail.leader.platform} />
                      <span>{fmtMoney(detail.leader.equity)}</span>
                    </div>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Positions opened on this account are copied to every member below.
                  </p>
                </div>
              )}

              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h4 className="text-sm font-semibold">Members ({detail.members.length})</h4>
                  <div className="flex gap-2">
                    <Button size="sm" variant="outline" className="h-8 border-input" onClick={() => setAddOpen(true)}>
                      <UserPlus className="mr-1 h-3.5 w-3.5" /> Add
                    </Button>
                    <Button
                      size="sm"
                      variant="destructive"
                      className="h-8"
                      onClick={() => deleteGroup(detail.id)}
                    >
                      <Trash2 className="mr-1 h-3.5 w-3.5" /> Delete group
                    </Button>
                  </div>
                </div>
                <div className="max-h-56 space-y-1.5 overflow-y-auto">
                  {detail.members.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-center justify-between rounded-lg border border-border bg-card/60 px-3 py-2 text-sm"
                    >
                      <div className="flex items-center gap-2">
                        {m.id === detail.leader_account_id ? (
                          <Crown className="h-3.5 w-3.5 text-warn" />
                        ) : null}
                        <span>{m.label}</span>
                        <PlatformBadge platform={m.platform} />
                      </div>
                      <div className="flex items-center gap-2 text-xs text-muted-foreground">
                        <span>{fmtMoney(m.equity)}</span>
                        {m.id !== detail.leader_account_id && (
                          <>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-7 px-2 text-xs text-warn"
                              onClick={() => setLeader(m.id)}
                            >
                              Make leader
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-7 px-2 text-xs text-down"
                              onClick={() => removeMember(m.id)}
                            >
                              Remove
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* add member dialog */}
      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent className="border-border bg-background">
          <DialogHeader>
            <DialogTitle>Add member account</DialogTitle>
          </DialogHeader>
          <Select value={addAccountId} onValueChange={setAddAccountId}>
            <SelectTrigger>
              <SelectValue placeholder="Choose an account" />
            </SelectTrigger>
            <SelectContent className="border-border bg-background">
              {accounts
                .filter((a) => !detail?.members.some((m) => m.id === a.id))
                .map((a) => (
                  <SelectItem key={a.id} value={a.id}>
                    {a.label} · {a.platform} · {fmtMoney(a.equity)}
                  </SelectItem>
                ))}
            </SelectContent>
          </Select>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button onClick={addMember} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              Add member
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
