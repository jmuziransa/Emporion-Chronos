"use client";

/**
 * Layouts (Plan §35.4) — the user's panel arrangement, saved as named
 * layouts in localStorage. The terminal never forgets the shape the user
 * left it in; the default is the calm one.
 */

import { useCallback, useEffect, useState } from "react";

export type TerminalLayout = {
  rightTab: "positions" | "orders" | "journal" | "alerts"
    | "pending" | "closed" | "history" | "balance" | "trades";
  leftOpen: boolean;
  timeframe: string;
  watch: string[];
};

const LAYOUT_KEY = "emporion.layouts";
const ACTIVE_KEY = "emporion.layout.active";

const DEFAULT_LAYOUT: TerminalLayout = {
  rightTab: "positions",
  leftOpen: true,
  timeframe: "M1",
  watch: [],
};

function readAll(): Record<string, TerminalLayout> {
  try {
    return JSON.parse(window.localStorage.getItem(LAYOUT_KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function useLayout() {
  const [layout, setLayout] = useState<TerminalLayout>(DEFAULT_LAYOUT);

  useEffect(() => {
    try {
      const active = window.localStorage.getItem(ACTIVE_KEY);
      const all = readAll();
      setLayout(active && all[active] ? all[active] : DEFAULT_LAYOUT);
    } catch { /* defaults */ }
  }, []);

  const update = useCallback((patch: Partial<TerminalLayout>) => {
    setLayout((prev) => {
      const next = { ...prev, ...patch };
      try {
        const active = window.localStorage.getItem(ACTIVE_KEY);
        if (active) {
          const all = readAll();
          all[active] = next;
          window.localStorage.setItem(LAYOUT_KEY, JSON.stringify(all));
        }
      } catch { /* storage full/blocked: the session still works */ }
      return next;
    });
  }, []);

  return [layout, update] as const;
}

export default function LayoutManager({ layout, onUpdate }: {
  layout: TerminalLayout;
  onUpdate: (patch: Partial<TerminalLayout>) => void;
}) {
  const [name, setName] = useState("");
  const [saved, setSaved] = useState<Record<string, TerminalLayout>>({});
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    setSaved(readAll());
    setActive(window.localStorage.getItem(ACTIVE_KEY));
  }, []);

  function save() {
    const key = name.trim();
    if (!key) return;
    const all = { ...readAll(), [key]: layout };
    window.localStorage.setItem(LAYOUT_KEY, JSON.stringify(all));
    window.localStorage.setItem(ACTIVE_KEY, key);
    setSaved(all);
    setActive(key);
    setName("");
  }

  function load(key: string) {
    const all = readAll();
    if (all[key]) {
      window.localStorage.setItem(ACTIVE_KEY, key);
      onUpdate(all[key]);
      setActive(key);
    }
  }

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
      <select style={{ width: 130, padding: "3px 6px" }} value={active ?? ""}
              onChange={(e) => load(e.target.value)}>
        <option value="">layout…</option>
        {Object.keys(saved).map((k) => <option key={k} value={k}>{k}</option>)}
      </select>
      <input style={{ width: 90, padding: "3px 6px" }} placeholder="save as…"
             value={name} onChange={(e) => setName(e.target.value)}
             onKeyDown={(e) => e.key === "Enter" && save()} />
      <button style={{ padding: "3px 8px" }} onClick={save}>Save</button>
    </div>
  );
}
