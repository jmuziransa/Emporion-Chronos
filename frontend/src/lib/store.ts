"use client";

import { create } from "zustand";
import type { PlatformEvent, User } from "@/lib/types";

export type View =
  | "overview"
  | "accounts"
  | "copiers"
  | "trade"
  | "analytics"
  | "market"
  | "admin";

interface SessionState {
  user: User | null;
  booted: boolean;
  view: View;
  events: PlatformEvent[];
  lastEventId: number;
  setUser: (u: User | null) => void;
  setBooted: (b: boolean) => void;
  setView: (v: View) => void;
  pushEvents: (evts: PlatformEvent[]) => void;
}

export const useSession = create<SessionState>((set) => ({
  user: null,
  booted: false,
  view: "overview",
  events: [],
  lastEventId: 0,
  setUser: (user) => set({ user, events: [], lastEventId: 0 }),
  setBooted: (booted) => set({ booted }),
  setView: (view) => set({ view }),
  pushEvents: (evts) =>
    set((state) => {
      if (!evts.length) return state;
      const merged = [...evts, ...state.events].slice(0, 300);
      const maxId = Math.max(state.lastEventId, ...evts.map((e) => e.id));
      return { events: merged, lastEventId: maxId };
    }),
}));
