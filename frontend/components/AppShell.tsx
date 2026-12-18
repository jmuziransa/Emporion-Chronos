"use client";

/**
 * The app shell (Plan §35.5, after the TradeLocker references) — the
 * left icon rail carries the navigation so the top of every screen
 * belongs to analytics. The rail follows the references' structure: the
 * brand, the version tag, a SPACES section (the platform's surfaces),
 * the kill switch, the settings gear (the settings areas, their labels),
 * the environment badge and the avatar — the account's context, never
 * buried (§44.9).
 */

import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import SettingsModal from "@/components/SettingsModal";

const NAV = [
  { id: "trade", href: "/trade", label: "Trade", icon: "chart" },
  { id: "insights", href: "/insights", label: "Insights", icon: "spark" },
  { id: "analysis", href: "/analysis", label: "Analysis", icon: "bars" },
  { id: "lab", href: "/lab", label: "Strategy Lab", icon: "flask" },
  { id: "library", href: "/library", label: "Library", icon: "book" },
  { id: "community", href: "/community", label: "Community", icon: "users" },
  { id: "copiers", href: "/copiers", label: "Copiers", icon: "copy" },
  { id: "replay", href: "/replay", label: "Replay", icon: "rewind" },
  { id: "competitions", href: "/competitions", label: "Competitions", icon: "trophy" },
] as const;

function Icon({ name }: { name: string }) {
  const common = {
    width: 18, height: 18, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  switch (name) {
    case "chart":
      return (
        <svg {...common}>
          <path d="M3 20h18" /><path d="M7 20V9" /><path d="M12 20V4" /><path d="M17 20v-7" />
        </svg>
      );
    case "spark":
      return (
        <svg {...common}>
          <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
          <path d="M18 16l.7 1.8L20.5 19l-1.8.7L18 21l-.7-1.8L15.5 18l1.8-.7z" />
        </svg>
      );
    case "bars":
      return (
        <svg {...common}>
          <path d="M4 20V10" /><path d="M9 20V4" /><path d="M14 20v-9" /><path d="M19 20v-5" />
          <path d="M3 20h18" />
        </svg>
      );
    case "flask":
      return (
        <svg {...common}>
          <path d="M9 3h6" /><path d="M10 3v6L4.5 18a2 2 0 0 0 1.8 3h11.4a2 2 0 0 0 1.8-3L14 9V3" />
          <path d="M7 15h10" />
        </svg>
      );
    case "book":
      return (
        <svg {...common}>
          <path d="M4 19V5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2z" /><path d="M4 19a2 2 0 0 0 2 2h14" />
        </svg>
      );
    case "users":
      return (
        <svg {...common}>
          <circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" />
          <path d="M16 4.5a3 3 0 0 1 0 7" /><path d="M17.5 14.4c2 .8 3.5 2.9 3.5 5.6" />
        </svg>
      );
    case "copy":
      return (
        <svg {...common}>
          <rect x="9" y="9" width="12" height="12" rx="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
        </svg>
      );
    case "rewind":
      return (
        <svg {...common}>
          <path d="M3 12a9 9 0 1 0 3-6.7" /><path d="M3 4v5h5" /><path d="M12 8v4l3 2" />
        </svg>
      );
    case "trophy":
      return (
        <svg {...common}>
          <path d="M8 21h8" /><path d="M12 17v4" />
          <path d="M7 4h10v6a5 5 0 0 1-10 0z" />
          <path d="M7 6H4a3 3 0 0 0 3 5" /><path d="M17 6h3a3 3 0 0 1-3 5" />
        </svg>
      );
    default:
      return null;
  }
}

export default function AppShell({
  nav, topbar, children,
}: { nav: string; topbar?: ReactNode; children: ReactNode }) {
  const [me, setMe] = useState<{ display_name?: string; email?: string } | null>(null);
  const [env, setEnv] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);

  // the avatar's initial and the environment badge — real identity, real
  // context (§34, §44.9), fetched once per shell
  useEffect(() => {
    api.get("/api/auth/me").then(setMe).catch(() => {});
    api.get("/api/accounts").then((rows) => {
      if (rows?.length) setEnv(String(rows[0].environment).toUpperCase());
    }).catch(() => {});
  }, []);

  const initial = (me?.display_name || me?.email || "?").slice(0, 1).toUpperCase();

  return (
    <div className="app-shell">
      <nav className="sidenav">
        <a href="/trade" className="sidenav-logo" title="Emporion Chronos">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
            <path d="M4 5v14" /><path d="M4 12h9" /><path d="M13 5v14" />
            <circle cx="19" cy="7" r="2.2" /><circle cx="19" cy="17" r="2.2" />
          </svg>
        </a>
        <div className="sidenav-version" title="the platform's version">0.1.0</div>

        <div className="sidenav-label">spaces</div>
        {NAV.map((item) => (
          <a key={item.id} href={item.href}
             className={`sidenav-item${nav === item.id ? " active" : ""}`}
             title={item.label} aria-label={item.label}>
            <Icon name={item.icon} />
          </a>
        ))}

        <span className="sidenav-spacer" />

        <a href="/kill" className="sidenav-item" title="Kill switch (§26.1)"
           aria-label="Kill switch">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
            <path d="M12 2v9" /><path d="M18.4 6.6a9 9 0 1 1-12.8 0" />
          </svg>
        </a>
        <button className="sidenav-item" title="Settings"
                aria-label="Settings" onClick={() => setSettingsOpen(true)}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.9 2.9l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.9-2.9l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.9-2.9l.1.1a1.7 1.7 0 0 0 1.9.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.2a1.7 1.7 0 0 0 1 1.5h0a1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.9 2.9l-.1.1a1.7 1.7 0 0 0-.3 1.9v0a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.2a1.7 1.7 0 0 0-1.4 1z" />
          </svg>
        </button>

        <div style={{ height: 6 }} />
        {env && (
          <span className={`sidenav-env env-${env.toLowerCase()}`}
                title="the active account's environment (§44.9)">
            {env === "LIVE" ? "LIVE" : env === "PAPER" ? "PAPER" : "DEMO"}
          </span>
        )}
        <a href="/login" className="sidenav-avatar"
           title={me?.display_name || me?.email || "sign in"}>
          {initial}
        </a>
      </nav>

      <div className="shell-main">
        {topbar !== undefined && <div className="analytics-bar">{topbar}</div>}
        <div className="shell-content">{children}</div>
      </div>

      {settingsOpen && <SettingsModal onClose={() => setSettingsOpen(false)} />}
    </div>
  );
}
