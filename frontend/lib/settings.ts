"use client";

/**
 * The platform settings (after TradeLocker's settings areas — "Settings
 * in TradeLocker", their support article): every toggle here is real and
 * wired; nothing decorative, nothing dead. Persisted in localStorage the
 * same way the layout is, so a reload keeps the trader's choices.
 */

import { useSyncExternalStore } from "react";

export type ChartSettings = {
  autoScale: boolean;
  logScale: boolean;
  priceLine: boolean;
  prevDayCloseLine: boolean;
  highLowLabels: boolean;
  countdown: boolean;
  crosshairStyle: "cross" | "dashed";
  watermark: boolean;
  precision: 5 | 2 | "auto";
  timezone: "local" | "utc";
};

export type PlatformSettings = {
  oneClickTrading: boolean;
  tradesOnChart: boolean;
  pushNotifications: boolean;
  showAskLine: boolean;
};

export type Settings = {
  platform: PlatformSettings;
  chart: ChartSettings;
};

export const DEFAULT_SETTINGS: Settings = {
  platform: {
    oneClickTrading: true,
    tradesOnChart: true,
    pushNotifications: false,
    showAskLine: true,
  },
  chart: {
    autoScale: true,
    logScale: false,
    priceLine: true,
    prevDayCloseLine: false,
    highLowLabels: true,
    countdown: true,
    crosshairStyle: "cross",
    watermark: true,
    precision: "auto",
    timezone: "local",
  },
};

const KEY = "emporion.settings";

function load(): Settings {
  if (typeof window === "undefined") return DEFAULT_SETTINGS;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return DEFAULT_SETTINGS;
    const saved = JSON.parse(raw);
    return {
      platform: { ...DEFAULT_SETTINGS.platform, ...saved.platform },
      chart: { ...DEFAULT_SETTINGS.chart, ...saved.chart },
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

let current: Settings | null = null;
const listeners = new Set<() => void>();

function get(): Settings {
  if (current === null) current = load();
  return current;
}

export function updateSettings(patch: {
  platform?: Partial<PlatformSettings>;
  chart?: Partial<ChartSettings>;
}) {
  const next: Settings = {
    platform: { ...get().platform, ...(patch.platform ?? {}) },
    chart: { ...get().chart, ...(patch.chart ?? {}) },
  };
  current = next;
  window.localStorage.setItem(KEY, JSON.stringify(next));
  listeners.forEach((l) => l());
}

/** Ask the browser for notification permission (the honest path: the
 * user grants it, or the toggle says it can't). */
export async function enableNotifications(): Promise<boolean> {
  if (typeof Notification === "undefined") return false;
  if (Notification.permission === "granted") return true;
  if (Notification.permission === "denied") return false;
  return (await Notification.requestPermission()) === "granted";
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useSettings(): Settings {
  return useSyncExternalStore(subscribe, get, () => DEFAULT_SETTINGS);
}
