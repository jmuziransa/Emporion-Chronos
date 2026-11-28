"use client";

import { useEffect, useState } from "react";
import { useSession } from "@/lib/store";
import { Landing } from "@/components/emporion/Landing";
import { AuthPanel } from "@/components/emporion/AuthPanel";
import { AppShell } from "@/components/emporion/AppShell";

/**
 * Single-page application shell:
 *   boot -> (session resolve) -> landing | auth | app
 * The phase is derived from `user` (set by AuthPanel / AppShell), so login and
 * logout re-render without effect-driven state churn.
 */
export default function Page() {
  const { user, booted, setBooted, setUser } = useSession();
  const [entered, setEntered] = useState(false); // user clicked "Open Platform"

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const res = await fetch("/api/auth/me", { cache: "no-store" });
        const data = (await res.json()) as { user: { id: string; email: string; role: string; created_at: string } | null };
        if (alive && data.user) {
          setUser(data.user);
          setEntered(true);
        }
      } catch {
        /* backend offline — landing still renders */
      }
      if (alive) setBooted(true);
    })();
    return () => {
      alive = false;
    };
  }, [setUser, setBooted]);

  if (!booted) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950">
        <div className="flex items-center gap-3 text-zinc-500">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-amber-400" />
          <span className="text-sm">Emporion Chronos — connecting…</span>
        </div>
      </div>
    );
  }

  if (user) return <AppShell />;
  if (entered) return <AuthPanel />;
  return <Landing onEnter={() => setEntered(true)} />;
}
