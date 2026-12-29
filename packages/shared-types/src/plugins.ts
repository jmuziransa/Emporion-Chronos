/**
 * Render-only WASM plugin ABI (Master Plan §60.4; D29; ADR-0005).
 *
 * HARD BOUNDARY: this ABI is render-only. It must NEVER expose
 * order-creation shapes — no place/cancel/modify order, no account
 * mutation, no credential access, no network host functions. The unit
 * tests in this package assert the absence mechanically, and CI repeats
 * the scan (static import scan + runtime probe). New host functions
 * require an ADR-level change, not a merge.
 */
import type { DurationMs, InstrumentId } from './brands.js';
import { TIMEFRAMES, type Timeframe } from './market-data.js';
import { isFiniteNumber, isOneOf, isOptional, isRecord, isString } from './guards.js';

export const PANEL_SLOT_KINDS = ['chart-overlay', 'panel', 'sidebar', 'modal'] as const;
export type PanelSlotKind = (typeof PANEL_SLOT_KINDS)[number];

export const PLUGIN_DATA_NEED_KINDS = [
  'bars',
  'ticks',
  'indicator-series',
  'instrument-metadata',
] as const;
export type PluginDataNeedKind = (typeof PLUGIN_DATA_NEED_KINDS)[number];

/** Where the plugin renders. */
export interface PanelSlotDeclaration {
  slot: PanelSlotKind;
  title: string;
}

/** What read-only data the plugin needs — that is the entire capability surface. */
export interface DataNeedDeclaration {
  kind: PluginDataNeedKind;
  instrument?: InstrumentId;
  timeframe?: Timeframe;
  indicatorId?: string;
}

/** Plugin manifest: panel slots + read-data needs and nothing more. */
export interface WasmPluginManifest {
  name: string;
  version: string;
  frameBudgetMs: DurationMs;
  panelSlots: readonly PanelSlotDeclaration[];
  dataNeeds: readonly DataNeedDeclaration[];
}

/**
 * The complete host function surface (render-only, deny-by-default).
 * Everything a plugin can call the host for: read the data series it
 * declared, read instrument metadata, check its frame budget, and emit a
 * diagnostic. There are deliberately no order, account, credential, or
 * network functions.
 */
export const WASM_HOST_ABI = Object.freeze([
  'read-series',
  'read-instrument-metadata',
  'frame-budget-elapsed',
  'emit-diagnostic',
] as const satisfies readonly string[]);
export type WasmHostFunctionName = (typeof WASM_HOST_ABI)[number];

/** A frame rendering request (host → plugin). */
export interface PluginRenderFrame {
  slotId: string;
  widthPx: number;
  heightPx: number;
  /** Data snapshot for the declared needs (plain numbers, no DOM objects). */
  series: Readonly<Record<string, readonly number[]>>;
}

/** Minimal drawing vocabulary a plugin may emit (host draws, plugin only computes). */
export type DrawCommand =
  | { kind: 'move-to'; x: number; y: number }
  | { kind: 'line-to'; x: number; y: number }
  | { kind: 'stroke'; color: string; widthPx: number }
  | { kind: 'fill-rect'; x: number; y: number; w: number; h: number; color: string }
  | { kind: 'fill-text'; x: number; y: number; color: string; sizePx: number; text: string };

/** A frame's render result (plugin → host). */
export interface PluginRenderResult {
  commands: readonly DrawCommand[];
  /** True when the plugin voluntarily skipped drawing this frame. */
  skipped: boolean;
}

export function isPanelSlotDeclaration(x: unknown): x is PanelSlotDeclaration {
  return isRecord(x) && isOneOf(PANEL_SLOT_KINDS, x.slot) && isString(x.title);
}

export function isDataNeedDeclaration(x: unknown): x is DataNeedDeclaration {
  if (!isRecord(x)) return false;
  return (
    isOneOf(PLUGIN_DATA_NEED_KINDS, x.kind) &&
    isOptional(isString, x.instrument) &&
    isOptional((v) => isOneOf(TIMEFRAMES, v), x.timeframe) &&
    isOptional(isString, x.indicatorId)
  );
}

export function isWasmPluginManifest(x: unknown): x is WasmPluginManifest {
  if (!isRecord(x)) return false;
  const slotsOk = Array.isArray(x.panelSlots) && x.panelSlots.every(isPanelSlotDeclaration);
  const needsOk = Array.isArray(x.dataNeeds) && x.dataNeeds.every(isDataNeedDeclaration);
  return (
    isString(x.name) &&
    isString(x.version) &&
    isFiniteNumber(x.frameBudgetMs) &&
    x.frameBudgetMs > 0 &&
    slotsOk &&
    needsOk
  );
}

export function isPluginRenderFrame(x: unknown): x is PluginRenderFrame {
  if (!isRecord(x)) return false;
  const seriesOk =
    isRecord(x.series) &&
    Object.values(x.series).every(
      (v) => Array.isArray(v) && v.every((n) => isFiniteNumber(n)),
    );
  return (
    isString(x.slotId) &&
    isFiniteNumber(x.widthPx) &&
    x.widthPx > 0 &&
    isFiniteNumber(x.heightPx) &&
    x.heightPx > 0 &&
    seriesOk
  );
}

export function isDrawCommand(x: unknown): x is DrawCommand {
  if (!isRecord(x)) return false;
  switch (x.kind) {
    case 'move-to':
    case 'line-to':
      return isFiniteNumber(x.x) && isFiniteNumber(x.y);
    case 'stroke':
      return isString(x.color) && isFiniteNumber(x.widthPx);
    case 'fill-rect':
      return (
        isFiniteNumber(x.x) && isFiniteNumber(x.y) && isFiniteNumber(x.w) && isFiniteNumber(x.h) && isString(x.color)
      );
    case 'fill-text':
      return (
        isFiniteNumber(x.x) && isFiniteNumber(x.y) && isString(x.color) && isFiniteNumber(x.sizePx) && isString(x.text)
      );
    default:
      return false;
  }
}

export function isPluginRenderResult(x: unknown): x is PluginRenderResult {
  if (!isRecord(x)) return false;
  return (
    Array.isArray(x.commands) &&
    x.commands.every(isDrawCommand) &&
    typeof x.skipped === 'boolean'
  );
}
