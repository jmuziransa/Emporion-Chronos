"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import {
  LayoutDashboard, Bell, BarChart3, Star, Globe,
  ScanSearch, CalendarDays, BookMarked, Bot, GitBranch,
  FlaskConical, Sparkles, MessageSquareCode, Settings2,
  Plug, ScrollText, Server, Settings,
  ChevronDown, ChevronRight, TrendingUp,
  Bitcoin, Wallet, Ghost, Crosshair, LineChart, Zap,
  Monitor, Search, BarChart2, Radio,
  DollarSign, Landmark, Fuel, Activity
} from "lucide-react";

/* ─────────────────────────────────────────────────────────────
   Nav tree types
   ───────────────────────────────────────────────────────────── */
interface NavLeaf  { kind: "leaf";  href: string; label: string; icon: React.ElementType; badge?: string }
interface NavGroup { kind: "group"; label: string; icon: React.ElementType; badge?: string; children: NavLeaf[] }
type NavItem = NavLeaf | NavGroup;

/* ─────────────────────────────────────────────────────────────
   Navigation structure
   ───────────────────────────────────────────────────────────── */
const NAV: NavItem[] = [
  { kind:"leaf", href:"/dashboard", label:"Dashboard", icon:LayoutDashboard },
  { kind:"leaf", href:"/alerts",    label:"Alerts",    icon:Bell, badge:"3" },

  { kind:"group", label:"Markets", icon:BarChart3, children:[
    { kind:"leaf", href:"/markets/overview",          label:"Market Overview",   icon:Globe        },
    { kind:"leaf", href:"/markets/watchlists",        label:"Watchlists",        icon:Star         },
    { kind:"leaf", href:"/markets/scanners",          label:"Scanners",          icon:ScanSearch   },
    { kind:"leaf", href:"/markets/economic-calendar", label:"Economic Calendar", icon:CalendarDays },
  ]},

  { kind:"group", label:"Trading", icon:Monitor, children:[
    { kind:"leaf", href:"/trading/terminal",    label:"Terminal",    icon:Monitor      },
    { kind:"leaf", href:"/trading/bots",        label:"Bots",        icon:Bot          },
    { kind:"leaf", href:"/trading/strategies",  label:"Strategies",  icon:GitBranch    },
    { kind:"leaf", href:"/trading/backtesting", label:"Backtesting", icon:FlaskConical },
  ]},

  { kind:"group", label:"Asset Classes", icon:Activity, children:[
    { kind:"leaf", href:"/assets/crypto",       label:"Crypto",       icon:Bitcoin   },
    { kind:"leaf", href:"/assets/forex",        label:"Forex",        icon:DollarSign },
    { kind:"leaf", href:"/assets/stocks",       label:"Stocks",       icon:Landmark   },
    { kind:"leaf", href:"/assets/indices",      label:"Indices",      icon:BarChart2  },
    { kind:"leaf", href:"/assets/commodities",  label:"Commodities",  icon:Fuel       },
    { kind:"leaf", href:"/assets/futures",      label:"Futures",      icon:Activity   },
  ]},

  { kind:"group", label:"Crypto", icon:Bitcoin, badge:"HOT", children:[
    { kind:"leaf", href:"/crypto/wallets",    label:"Wallets",    icon:Wallet },
    { kind:"leaf", href:"/crypto/meme-coins", label:"Meme Coins", icon:Ghost  },
    { kind:"leaf", href:"/crypto/meme-coins/scanner",    label:"MC Scanner",    icon:Search    },
    { kind:"leaf", href:"/crypto/meme-coins/trading",    label:"MC Trading",    icon:Crosshair },
    { kind:"leaf", href:"/crypto/meme-coins/analytics",  label:"MC Analytics",  icon:LineChart },
    { kind:"leaf", href:"/crypto/meme-coins/automation", label:"Automation",    icon:Zap       },
  ]},

  { kind:"leaf", href:"/journal", label:"Journal", icon:BookMarked },

  { kind:"group", label:"AI", icon:Sparkles, badge:"NEW", children:[
    { kind:"leaf", href:"/ai/agents",  label:"Agents",           icon:Sparkles          },
    { kind:"leaf", href:"/ai/console", label:"Analysis Console", icon:MessageSquareCode },
  ]},

  { kind:"group", label:"System", icon:Settings2, children:[
    { kind:"leaf", href:"/system/infrastructure", label:"Infrastructure", icon:Server     },
    { kind:"leaf", href:"/system/integrations",   label:"Integrations",   icon:Plug       },
    { kind:"leaf", href:"/system/logs",           label:"Logs",           icon:ScrollText },
  ]},
];

/* ─────────────────────────────────────────────────────────────
   NavLeaf component
   ───────────────────────────────────────────────────────────── */
function Leaf({
  item, open, depth = 0,
}: { item: NavLeaf; open: boolean; depth?: number }) {
  const pathname = usePathname();
  const isActive =
    pathname === item.href ||
    (item.href !== "/" && pathname.startsWith(item.href + "/"));
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      title={!open ? item.label : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded-md py-[7px] text-[11px] font-medium transition-colors",
        depth > 0 ? "pl-7 pr-2" : "px-2",
        !open && "justify-center !px-2",
        isActive
          ? "bg-primary text-primary-foreground shadow-sm"
          : "text-muted-foreground hover:bg-accent hover:text-accent-foreground",
      )}
    >
      <Icon className={cn("h-[15px] w-[15px] shrink-0", isActive && "text-primary-foreground")} />
      {open && <span className="flex-1 truncate leading-none">{item.label}</span>}
      {open && item.badge && (
        <span className="rounded-full bg-red-500 px-1 text-[8px] font-bold leading-3 text-white py-0.5 min-w-[14px] text-center">
          {item.badge}
        </span>
      )}
    </Link>
  );
}

/* ─────────────────────────────────────────────────────────────
   NavGroup component
   ───────────────────────────────────────────────────────────── */
function Group({ item, open }: { item: NavGroup; open: boolean }) {
  const pathname      = usePathname();
  const isChildActive = item.children.some(
    c => pathname === c.href || pathname.startsWith(c.href + "/"),
  );
  const [exp, setExp] = React.useState(isChildActive);
  const Icon          = item.icon;

  if (!open) {
    return (
      <div className="flex justify-center">
        <button
          title={item.label}
          className={cn(
            "p-2 rounded-md transition-colors",
            isChildActive
              ? "text-primary"
              : "text-muted-foreground hover:bg-accent hover:text-accent-foreground",
          )}
        >
          <Icon className="h-[15px] w-[15px]" />
        </button>
      </div>
    );
  }

  return (
    <div>
      <button
        onClick={() => setExp(e => !e)}
        className={cn(
          "w-full flex items-center gap-2.5 rounded-md px-2 py-[7px]",
          "text-[10px] font-semibold uppercase tracking-wider transition-colors",
          isChildActive
            ? "text-primary"
            : "text-muted-foreground hover:bg-accent hover:text-accent-foreground",
        )}
      >
        <Icon className={cn("h-[15px] w-[15px] shrink-0", isChildActive && "text-primary")} />
        <span className="flex-1 text-left">{item.label}</span>
        {item.badge && (
          <span className="rounded bg-primary/20 px-1 text-[8px] font-bold text-primary">
            {item.badge}
          </span>
        )}
        {exp
          ? <ChevronDown  className="h-3 w-3 shrink-0" />
          : <ChevronRight className="h-3 w-3 shrink-0" />}
      </button>

      {exp && (
        <div className="mt-0.5 space-y-0.5 border-l border-border/40 ml-[18px]">
          {item.children.map(child => (
            <Leaf key={child.href} item={child} open={open} depth={1} />
          ))}
        </div>
      )}
    </div>
  );
}

/* ─────────────────────────────────────────────────────────────
   Sidebar root
   ───────────────────────────────────────────────────────────── */
interface SidebarProps { open: boolean; onToggle: () => void }

export function Sidebar({ open, onToggle }: SidebarProps) {
  return (
    <aside
      className={cn(
        "relative flex flex-col shrink-0 border-r border-border bg-card",
        "transition-all duration-300 ease-in-out overflow-hidden h-screen",
        open ? "w-56" : "w-[46px]",
      )}
    >
      {/* ── Logo ─────────────────────────────────────── */}
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-border pl-3 pr-2">
        {open ? (
          <Link href="/dashboard" className="flex items-center gap-2 min-w-0">
            <div className="h-6 w-6 shrink-0 rounded-md bg-primary flex items-center justify-center shadow-[0_0_10px_rgba(var(--primary),0.5)]">
              <TrendingUp className="h-3.5 w-3.5 text-primary-foreground" />
            </div>
            <span className="text-sm font-bold tracking-tight truncate bg-clip-text text-transparent bg-gradient-to-r from-primary to-primary/60">
              MJ TRADER
            </span>
          </Link>
        ) : (
          <Link href="/dashboard" className="w-full flex items-center justify-center">
            <div className="h-6 w-6 rounded-md bg-primary flex items-center justify-center shadow-[0_0_10px_rgba(var(--primary),0.5)]">
              <TrendingUp className="h-3.5 w-3.5 text-primary-foreground" />
            </div>
          </Link>
        )}
        <button
          onClick={onToggle}
          aria-label="Toggle sidebar"
          className={cn(
            "shrink-0 h-5 w-5 flex items-center justify-center rounded",
            "text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors",
            !open && "absolute right-1.5 top-3.5",
          )}
        >
          <ChevronRight className={cn("h-3 w-3 transition-transform duration-300", open && "rotate-180")} />
        </button>
      </div>

      {/* ── Nav ──────────────────────────────────────── */}
      <nav className="flex-1 overflow-y-auto scrollbar-none py-2 px-1.5 space-y-0.5">
        {NAV.map(item =>
          item.kind === "leaf"
            ? <Leaf  key={(item as NavLeaf).href}   item={item as NavLeaf}  open={open} />
            : <Group key={(item as NavGroup).label} item={item as NavGroup} open={open} />,
        )}
      </nav>

      {/* ── Bottom (Settings + User chip only) ────── */}
      <div className="shrink-0 border-t border-border p-2 space-y-2">
        <Leaf
          item={{ kind:"leaf", href:"/settings", label:"Settings", icon:Settings }}
          open={open}
        />

        <div className={cn("flex items-center gap-2 rounded-md bg-muted/50 p-2 border border-border/50", !open && "justify-center")}>
          <div className="h-7 w-7 shrink-0 rounded-full bg-primary/20 flex items-center justify-center text-[10px] font-bold text-primary ring-1 ring-primary/30">
            MJ
          </div>
          {open && (
            <div className="min-w-0">
              <p className="text-[11px] font-medium text-foreground truncate">MJ Admin</p>
              <p className="text-[9px] text-muted-foreground flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-primary inline-block"></span>
                Pro Plan
              </p>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
