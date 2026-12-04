"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { FeatureRequest } from "@/lib/types";
import { EmptyState, SkeletonRows, StatusBadge } from "./bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { toast } from "sonner";
import { ChevronUp, ChevronDown, Lightbulb, Plus } from "lucide-react";

export function FeedbackView() {
  const [requests, setRequests] = useState<FeatureRequest[] | null>(null);
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const res = await api.get<{ requests: FeatureRequest[] }>("feature-requests");
    if (res.ok) setRequests(res.data.requests);
  };
  useEffect(() => {
    const initial = setTimeout(load, 0); // deferred fetch-on-mount
    return () => clearTimeout(initial);
  }, []);

  const create = async () => {
    if (title.trim().length < 3) {
      toast.error("Give the request a title (3+ characters)");
      return;
    }
    setBusy(true);
    const res = await api.post<{ detail?: string }>("feature-requests", {
      title: title.trim(),
      body: body.trim(),
    });
    setBusy(false);
    if (res.ok) {
      toast.success("Request posted — you automatically voted for it");
      setOpen(false);
      setTitle("");
      setBody("");
      load();
    } else {
      const detail = (res.data as { detail?: string })?.detail;
      toast.error(typeof detail === "string" ? detail : "Failed to post");
    }
  };

  const vote = async (r: FeatureRequest) => {
    const res = r.voted
      ? await api.post(`feature-requests/${r.id}/unvote`)
      : await api.post(`feature-requests/${r.id}/vote`);
    if (res.ok) load();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Feature Requests</h2>
          <p className="text-sm text-muted-foreground">
            Shape the roadmap — post ideas, vote for what matters, track their status.
          </p>
        </div>
        <Button onClick={() => setOpen(true)} className="bg-amber-500 text-zinc-950 hover:bg-primary">
          <Plus className="mr-1 h-4 w-4" /> New Request
        </Button>
      </div>

      {requests === null ? (
        <SkeletonRows rows={3} />
      ) : requests.length === 0 ? (
        <EmptyState
          title="No requests yet"
          hint="Be the first: what would make your trading easier?"
        />
      ) : (
        <div className="space-y-3">
          {requests.map((r) => (
            <div
              key={r.id}
              className="flex items-start gap-4 rounded-xl border border-border bg-card/60 p-5"
            >
              <button
                onClick={() => vote(r)}
                className={`flex w-14 shrink-0 flex-col items-center rounded-lg border px-2 py-2 transition-colors ${
                  r.voted
                    ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                    : "border-border bg-background/60 text-muted-foreground hover:border-amber-500/30 hover:text-amber-300"
                }`}
                title={r.voted ? "Remove vote" : "Vote"}
              >
                {r.voted ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
                <span className="font-mono text-sm font-semibold tabular-nums">{r.votes}</span>
              </button>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-foreground">{r.title}</span>
                  <StatusBadge status={r.status === "open" ? "active" : r.status} />
                </div>
                {r.body && (
                  <p className="mt-1 whitespace-pre-wrap text-sm text-muted-foreground">{r.body}</p>
                )}
                <div className="mt-2 text-xs text-muted-foreground/60">
                  by {r.author} · {new Date(r.created_at).toLocaleDateString()}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="border-border bg-background sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-foreground">
              <Lightbulb className="h-4 w-4 text-amber-400" /> New Feature Request
            </DialogTitle>
            <DialogDescription className="text-muted-foreground">
              The most-voted requests get planned first.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-2">
              <Label className="text-foreground/80">Title</Label>
              <Input
                className="border-border bg-card"
                placeholder="Add TradingView alerts as a signal source"
                value={title}
                maxLength={120}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label className="text-foreground/80">Details (optional)</Label>
              <Textarea
                className="border-border bg-card"
                rows={4}
                placeholder="What problem does this solve for you?"
                value={body}
                maxLength={4000}
                onChange={(e) => setBody(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" className="border-border" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={create} disabled={busy} className="bg-amber-500 text-zinc-950 hover:bg-primary">
              {busy ? "Posting…" : "Post request"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
