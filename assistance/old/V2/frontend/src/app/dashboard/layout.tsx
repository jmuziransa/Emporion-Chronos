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
  ArrowLeftRight,
  FlaskConical,
  Beaker,
  Sigma,
  Bot,
  Globe2,
  Activity,
  ShieldAlert,
  BookOpenCheck,
  Zap,
  Store,
  Lightbulb,
  Settings,
  ShieldCheck,
  Clock3,
  LogOut,
  ExternalLink,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { User } from "@/lib/types";

type NavItem = { href: string; label: string; icon: React.ReactNode; adminOnly?: boolean };
type NavSection = { title: string; items: NavItem[] };

const NAV_SECTIONS: NavSection[] = [
  {
    title: "Overview",
    items: [
      { href: "/dashboard", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
    ],
  },
  {
    title: "Trading",
    items: [
      { href: "/dashboard/copier", label: "Copier", icon: <Copy className="h-4 w-4" /> },
      { href: "/dashboard/accounts", label: "Accounts", icon: <Wallet className="h-4 w-4" /> },
      { href: "/dashboard/groups", label: "Groups", icon: <Users className="h-4 w-4" /> },
      { href: "/dashboard/trade", label: "Trade", icon: <ArrowLeftRight className="h-4 w-4" /> },
    ],
  },
  {
    title: "Research",
    items: [
      { href: "/dashboard/strategies", label: "Strategies", icon: <FlaskConical className="h-4 w-4" /> },
      { href: "/dashboard/backtests", label: "Backtests", icon: <Beaker className="h-4 w-4" /> },
      { href: "/dashboard/quant", label: "Quant", icon: <Sigma className="h-4 w-4" /> },
      { href: "/dashboard/agents", label: "AI Agents", icon: <Bot className="h-4 w-4" /> },
    ],
  },
  {
    title: "Intelligence",
    items: [
      { href: "/dashboard/market", label: "Market", icon: <Globe2 className="h-4 w-4" /> },
      { href: "/dashboard/monitoring", label: "Monitoring", icon: <Activity className="h-4 w-4" /> },
    ],
  },
  {
    title: "Manage",
    items: [
      { href: "/dashboard/risk", label: "Risk", icon: <ShieldAlert className="h-4 w-4" /> },
      { href: "/dashboard/analytics", label: "Analytics", icon: <BookOpenCheck className="h-4 w-4" /> },
      { href: "/dashboard/automations", label: "Automations", icon: <Zap className="h-4 w-4" /> },
      { href: "/dashboard/marketplace", label: "Marketplace", icon: <Store className="h-4 w-4" /> },
      { href: "/dashboard/feedback", label: "Feature Requests", icon: <Lightbulb className="h-4 w-4" /> },
      { href: "/dashboard/settings", label: "Settings", icon: <Settings className="h-4 w-4" /> },
      { href: "/dashboard/admin", label: "Admin", icon: <ShieldCheck className="h-4 w-4" />, adminOnly: true },
    ],
  },
];

const NAV: NavItem[] = NAV_SECTIONS.flatMap((s) => s.items);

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
      <div className="flex min-h-screen items-center justify-center bg-background">
        <div className="flex items-center gap-3 text-muted-foreground">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-primary" />
          <span className="text-sm">Emporion Chronos — connecting…</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-background">
        <AuthPanel />
      </div>
    );
  }

  const initials = (user?.email || "?").slice(0, 2).toUpperCase();

  const NavLink = ({ n }: { n: NavItem }) => {
    const active = pathname === n.href;
    return (
      <Link
        href={n.href}
        className={cn(
          "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition",
          active
            ? "bg-warn-soft text-warn ring-1 ring-ring"
            : "text-muted-foreground hover:bg-card hover:text-foreground/90"
        )}
      >
        {n.icon} {n.label}
      </Link>
    );
  };

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-border bg-background md:flex">
        <Link href="/" className="flex items-center gap-2 px-5 py-5">
          <Clock3 className="h-6 w-6 text-warn" />
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-tight">
              Emporion <span className="text-warn">Chronos</span>
            </div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground/60">universal trading platform</div>
          </div>
        </Link>

        <nav className="flex-1 space-y-4 overflow-y-auto px-3 pb-4">
          {NAV_SECTIONS.map((section) => (
            <div key={section.title} className="space-y-0.5">
              <div className="px-3 pb-1 pt-3 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground/60 first:pt-0">
                {section.title}
              </div>
              {section.items
                .filter((n) => !n.adminOnly || user?.role === "admin")
                .map((n) => (
                  <NavLink key={n.href} n={n} />
                ))}
            </div>
          ))}
        </nav>

        <div className="border-t border-border p-4">
          <a
            href="/api/proxy/health"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-1.5 text-xs text-muted-foreground/60 hover:text-muted-foreground"
          >
            <ExternalLink className="h-3 w-3" /> API health
          </a>
        </div>
      </aside>

      {/* main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-border bg-background/80 px-6 py-3 backdrop-blur">
          <div className="flex items-center gap-3 md:hidden">
            <Clock3 className="h-5 w-5 text-warn" />
            <span className="text-sm font-bold">Emporion Chronos</span>
          </div>
          <div className="hidden md:block" />
          <div className="flex items-center gap-3">
            <span className="hidden rounded-md border border-border bg-card px-2 py-1 text-xs text-muted-foreground sm:block">
              {user?.role}
            </span>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" className="h-9 w-9 rounded-full p-0">
                  <Avatar className="h-9 w-9">
                    <AvatarFallback className="bg-warn-soft text-xs font-semibold text-warn">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="border-border bg-background">
                <DropdownMenuLabel>{user?.email}</DropdownMenuLabel>
                <DropdownMenuSeparator className="bg-accent" />
                <DropdownMenuItem onClick={logout} className="text-down focus:text-red-300">
                  <LogOut className="mr-2 h-4 w-4" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        {/* mobile nav */}
        <div className="flex gap-1 overflow-x-auto border-b border-border px-3 py-2 md:hidden">
          {NAV.filter((n) => !n.adminOnly || user?.role === "admin").map((n) => {
            const active = pathname === n.href;
            return (
              <Link
                key={n.href}
                href={n.href}
                className={cn(
                  "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                  active ? "bg-warn-soft text-warn" : "text-muted-foreground"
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
