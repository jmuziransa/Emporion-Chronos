"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useSession } from "@/lib/store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { Clock3, LogIn, UserPlus, Zap } from "lucide-react";

export function AuthPanel() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const setUser = useSession((s) => s.setUser);

  const authenticate = async (path: string, body: Record<string, string>) => {
    setBusy(true);
    const res = await fetch(`/api/auth/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    setBusy(false);
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.user) {
      setUser(data.user);
      toast.success(`Welcome, ${data.user.email}`);
    } else {
      toast.error(typeof data.detail === "string" ? data.detail : "Authentication failed");
    }
  };

  const submit = async () => {
    if (mode === "login") await authenticate("login", { email, password });
    else await authenticate("register", { email, password });
  };

  const demo = async () => {
    await authenticate("login", { email: "demo@emporion.local", password: "demo1234" });
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-warn-soft ring-1 ring-ring">
            <Clock3 className="h-7 w-7 text-warn" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-50">
            Emporion <span className="text-warn">Chronos</span>
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">Copier · Groups · Strategies · Smart execution · Monitoring</p>
        </div>

        <div className="rounded-2xl border border-border bg-card/60 p-6 backdrop-blur">
          <div className="mb-5 grid grid-cols-2 gap-1 rounded-lg bg-card p-1">
            <button
              onClick={() => setMode("login")}
              className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-sm font-medium transition ${
                mode === "login" ? "bg-warn-soft text-warn" : "text-muted-foreground hover:text-foreground/80"
              }`}
            >
              <LogIn className="h-3.5 w-3.5" /> Sign in
            </button>
            <button
              onClick={() => setMode("register")}
              className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-sm font-medium transition ${
                mode === "register" ? "bg-warn-soft text-warn" : "text-muted-foreground hover:text-foreground/80"
              }`}
            >
              <UserPlus className="h-3.5 w-3.5" /> Create account
            </button>
          </div>

          <div className="space-y-4">
            <div className="space-y-2">
              <Label className="text-foreground/80">Email</Label>
              <Input
                className="border-border bg-background"
                type="email"
                autoComplete="email"
                placeholder="trader@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && submit()}
              />
            </div>
            <div className="space-y-2">
              <Label className="text-foreground/80">Password</Label>
              <Input
                className="border-border bg-background"
                type="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                placeholder={mode === "register" ? "min 8 characters" : ""}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && submit()}
              />
            </div>
            <Button
              onClick={submit}
              disabled={busy || !email || !password}
              className="w-full bg-amber-500 font-semibold text-zinc-950 hover:bg-primary"
            >
              {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
            </Button>
            {mode === "register" && (
              <p className="text-center text-xs text-muted-foreground/60">
                The first account created becomes the platform admin.
              </p>
            )}
          </div>

          <div className="my-5 flex items-center gap-3">
            <div className="h-px flex-1 bg-accent" />
            <span className="text-xs text-muted-foreground/60">or</span>
            <div className="h-px flex-1 bg-accent" />
          </div>

          <Button
            onClick={demo}
            disabled={busy}
            variant="outline"
            className="w-full border-amber-500/40 bg-warn-soft text-warn hover:bg-amber-500/20 hover:text-amber-200"
          >
            <Zap className="mr-1.5 h-4 w-4" /> Explore the live demo (paper trading)
          </Button>
          <p className="mt-3 text-center text-xs text-muted-foreground/60">
            Demo ships with a leader account, followers, a follow-the-leader group and a starter strategy.
          </p>
        </div>
      </div>
    </div>
  );
}
