"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useSession } from "@/lib/store";
import { AuthPanel } from "@/components/emporion/AuthPanel";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  LayoutDashboard,
  Wallet,
  Copy,
  Users,
  BrainCircuit,
  ArrowLeftRight,
  LineChart,
  Globe2,
  Activity,
  ShieldCheck,
  Clock3,
  LogOut,
  ExternalLink,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { User } from "@/lib/types";

const NAV: Array<{ href: string; label: string; icon: React.ReactNode; adminOnly?: boolean }> = [
  { href: "/dashboard", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
  { href: "/dashboard/accounts", label: "Accounts", icon: <Wallet className="h-4 w-4" /> },
  { href: "/dashboard/copier", label: "Copier", icon: <Copy className="h-4 w-4" /> },
  { href: "/dashboard/groups", label: "Groups", icon: <Users className="h-4 w-4" /> },
  { href: "/dashboard/strategies", label: "Strategies", icon: <BrainCircuit className="h-4 w-4" /> },
  { href: "/dashboard/trade", label: "Trade", icon: <ArrowLeftRight className="h-4 w-4" /> },
  { href: "/dashboard/analyzer", label: "Analyzer", icon: <LineChart className="h-4 w-4" /> },
  { href: "/dashboard/market", label: "Market", icon: <Globe2 className="h-4 w-4" /> },
  { href: "/dashboard/monitoring", label: "Monitoring", icon: <Activity className="h-4 w-4" /> },
  { href: "/dashboard/admin", label: "Admin", icon: <ShieldCheck className="h-4 w-4" />, adminOnly: true },
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { user, booted, setUser, setBooted } = useSession();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const res = await fetch("/api/auth/me", { cache: "no-store" });
        const data = (await res.json()) as { user: User | null };
        if (alive && data.user) setUser(data.user);
      } catch {
        /* backend offline — auth panel will show */
      }
      if (alive) setBooted(true);
    })();
    return () => {
      alive = false;
    };
  }, [setUser, setBooted]);

  const logout = async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    setUser(null);
    router.push("/");
  };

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

  if (!user) {
    return (
      <div className="min-h-screen bg-zinc-950">
        <AuthPanel />
      </div>
    );
  }

  const initials = (user?.email || "?").slice(0, 2).toUpperCase();
  const nav = NAV.filter((n) => !n.adminOnly || user?.role === "admin");

  return (
    <div className="flex min-h-screen bg-zinc-950 text-zinc-100">
      {/* sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-zinc-800/60 bg-zinc-950 md:flex">
        <Link href="/" className="flex items-center gap-2 px-5 py-5">
          <Clock3 className="h-6 w-6 text-amber-400" />
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-tight">
              Emporion <span className="text-amber-400">Chronos</span>
            </div>
            <div className="text-[10px] uppercase tracking-widest text-zinc-600">trading platform</div>
          </div>
        </Link>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 pb-4">
          {nav.map((n) => {
            const active = pathname === n.href;
            return (
              <Link
                key={n.href}
                href={n.href}
                className={cn(
                  "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition",
                  active
                    ? "bg-amber-500/10 text-amber-300 ring-1 ring-amber-500/30"
                    : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                )}
              >
                {n.icon} {n.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-zinc-800/60 p-4">
          <a
            href="/api/proxy/health"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-1.5 text-xs text-zinc-600 hover:text-zinc-400"
          >
            <ExternalLink className="h-3 w-3" /> API health
          </a>
        </div>
      </aside>

      {/* main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-zinc-800/60 bg-zinc-950/80 px-6 py-3 backdrop-blur">
          <div className="flex items-center gap-3 md:hidden">
            <Clock3 className="h-5 w-5 text-amber-400" />
            <span className="text-sm font-bold">Emporion Chronos</span>
          </div>
          <div className="hidden md:block" />
          <div className="flex items-center gap-3">
            <span className="hidden rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-500 sm:block">
              {user?.role}
            </span>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" className="h-9 w-9 rounded-full p-0">
                  <Avatar className="h-9 w-9">
                    <AvatarFallback className="bg-amber-500/15 text-xs font-semibold text-amber-300">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="border-zinc-800 bg-zinc-950">
                <DropdownMenuLabel>{user?.email}</DropdownMenuLabel>
                <DropdownMenuSeparator className="bg-zinc-800" />
                <DropdownMenuItem onClick={logout} className="text-red-400 focus:text-red-300">
                  <LogOut className="mr-2 h-4 w-4" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        {/* mobile nav */}
        <div className="flex gap-1 overflow-x-auto border-b border-zinc-800/60 px-3 py-2 md:hidden">
          {nav.map((n) => {
            const active = pathname === n.href;
            return (
              <Link
                key={n.href}
                href={n.href}
                className={cn(
                  "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                  active ? "bg-amber-500/10 text-amber-300" : "text-zinc-400"
                )}
              >
                {n.icon} {n.label}
              </Link>
            );
          })}
        </div>

        <main className="flex-1 overflow-x-hidden p-6">{children}</main>
      </div>
    </div>
  );
}
