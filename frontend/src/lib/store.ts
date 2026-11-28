"use client";

import { create } from "zustand";
import type { PlatformEvent, User } from "@/lib/types";

interface SessionState {
  user: User | null;
  booted: boolean;
  events: PlatformEvent[];
  lastEventId: number;
  setUser: (u: User | null) => void;
  setBooted: (b: boolean) => void;
  pushEvents: (evts: PlatformEvent[]) => void;
}

/** Session store — routing lives in the URL (/dashboard/...), not here. */
export const useSession = create<SessionState>((set) => ({
  user: null,
  booted: false,
  events: [],
  lastEventId: 0,
  setUser: (user) => set({ user, events: [], lastEventId: 0 }),
  setBooted: (booted) => set({ booted }),
  pushEvents: (evts) =>
    set((state) => {
      if (!evts.length) return state;
      const merged = [...evts, ...state.events].slice(0, 300);
      const maxId = Math.max(state.lastEventId, ...evts.map((e) => e.id));
      return { events: merged, lastEventId: maxId };
    }),
}));
