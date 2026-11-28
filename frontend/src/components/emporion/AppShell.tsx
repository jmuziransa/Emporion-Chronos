"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useSession, type View } from "@/lib/store";
import type { User } from "@/lib/types";
import { OverviewView } from "./OverviewView";
import { AccountsView } from "./AccountsView";
import { CopiersView } from "./CopiersView";
import { TradeView } from "./TradeView";
import { AnalyticsView } from "./AnalyticsView";
import { MarketView } from "./MarketView";
import { AdminView } from "./AdminView";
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
  ArrowLeftRight,
  LineChart,
  Globe2,
  ShieldCheck,
  Clock3,
  LogOut,
  ExternalLink,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV: Array<{ id: View; label: string; icon: React.ReactNode; adminOnly?: boolean }> = [
  { id: "overview", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
  { id: "accounts", label: "Accounts", icon: <Wallet className="h-4 w-4" /> },
  { id: "copiers", label: "Copiers", icon: <Copy className="h-4 w-4" /> },
  { id: "trade", label: "Trade", icon: <ArrowLeftRight className="h-4 w-4" /> },
  { id: "analytics", label: "Analyzer", icon: <LineChart className="h-4 w-4" /> },
  { id: "market", label: "Market", icon: <Globe2 className="h-4 w-4" /> },
  { id: "admin", label: "Admin", icon: <ShieldCheck className="h-4 w-4" />, adminOnly: true },
];

export function AppShell() {
  const { user, view, setView, setUser } = useSession();
  const [engineOn, setEngineOn] = useState(true);

  useEffect(() => {
    const check = async () => {
      const res = await api.get<{ engine?: { running: boolean } }>("health");
      if (res.ok && res.data.engine) setEngineOn(res.data.engine.running);
    };
    check();
    const t = setInterval(check, 5000);
    return () => clearInterval(t);
  }, []);

  const logout = async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    setUser(null);
  };

  const initials = (user?.email || "?").slice(0, 2).toUpperCase();
  const nav = NAV.filter((n) => !n.adminOnly || user?.role === "admin");

  return (
    <div className="flex min-h-screen bg-zinc-950 text-zinc-100">
      {/* sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-zinc-800/60 bg-zinc-950 md:flex">
        <div className="flex items-center gap-2 px-5 py-5">
          <Clock3 className="h-6 w-6 text-amber-400" />
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-tight">
              Emporion <span className="text-amber-400">Chronos</span>
            </div>
            <div className="text-[10px] uppercase tracking-widest text-zinc-600">trade copier</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3">
          {nav.map((n) => (
            <button
              key={n.id}
              onClick={() => setView(n.id)}
              className={cn(
                "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition",
                view === n.id
                  ? "bg-amber-500/10 text-amber-300 ring-1 ring-amber-500/30"
                  : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
              )}
            >
              {n.icon} {n.label}
            </button>
          ))}
        </nav>

        <div className="border-t border-zinc-800/60 p-4">
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <span className={cn("h-2 w-2 rounded-full", engineOn ? "bg-emerald-500" : "bg-red-500")} />
            Engine {engineOn ? "running" : "stopped"}
          </div>
          <a
            href="http://localhost:8000/docs"
            target="_blank"
            rel="noreferrer"
            className="mt-2 flex items-center gap-1.5 text-xs text-zinc-600 hover:text-zinc-400"
          >
            <ExternalLink className="h-3 w-3" /> API docs (OpenAPI)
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
          {nav.map((n) => (
            <button
              key={n.id}
              onClick={() => setView(n.id)}
              className={cn(
                "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                view === n.id ? "bg-amber-500/10 text-amber-300" : "text-zinc-400"
              )}
            >
              {n.icon} {n.label}
            </button>
          ))}
        </div>

        <main className="flex-1 overflow-x-hidden p-6">
          {view === "overview" && <OverviewView />}
          {view === "accounts" && <AccountsView />}
          {view === "copiers" && <CopiersView />}
          {view === "trade" && <TradeView />}
          {view === "analytics" && <AnalyticsView />}
          {view === "market" && <MarketView />}
          {view === "admin" && user?.role === "admin" && <AdminView />}
        </main>
      </div>
    </div>
  );
}
