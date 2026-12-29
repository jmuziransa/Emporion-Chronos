import { describe, expect, it } from 'vitest';
import {
  durMs,
  instrumentId,
  isDrawCommand,
  isPluginRenderFrame,
  isPluginRenderResult,
  isWasmPluginManifest,
  PANEL_SLOT_KINDS,
  PLUGIN_DATA_NEED_KINDS,
  WASM_HOST_ABI,
  type DrawCommand,
  type PluginRenderFrame,
  type PluginRenderResult,
  type WasmHostFunctionName,
  type WasmPluginManifest,
} from '../src/index.js';

/**
 * The render-only ABI must never grow order shapes (ADR-0005, D29).
 * Anything that lets a plugin place/cancel/modify orders, touch accounts,
 * read credentials, or open network connections is forbidden — this test
 * scans mechanically so the invariant does not rely on review alone.
 */
const FORBIDDEN_ABI_PATTERN =
  /(order|trade|trading|position|fill|buy|sell|cancel|modify|dispatch|place|credential|password|token|secret|api[-_]?key|auth|session|account|wallet|margin|leverage|network|http|fetch|socket|websocket|connect)/i;

const manifest: WasmPluginManifest = {
  name: 'spread-heatmap',
  version: '1.0.0',
  frameBudgetMs: durMs(16),
  panelSlots: [{ slot: 'panel', title: 'Spread heatmap' }],
  dataNeeds: [{ kind: 'ticks', instrument: instrumentId('EURUSD') }],
};

const renderFrame: PluginRenderFrame = {
  slotId: 'panel-0',
  widthPx: 640,
  heightPx: 480,
  series: { ticks: [1.0841, 1.0842, 1.0843] },
};

const drawCommands: readonly DrawCommand[] = [
  { kind: 'move-to', x: 0, y: 0 },
  { kind: 'line-to', x: 10, y: 10 },
  { kind: 'stroke', color: '#3366ff', widthPx: 1.5 },
  { kind: 'fill-rect', x: 10, y: 10, w: 50, h: 20, color: '#113355' },
  { kind: 'fill-text', x: 12, y: 25, color: '#eeeeee', sizePx: 11, text: 'spread 0.6p' },
];

const renderResult: PluginRenderResult = { commands: drawCommands, skipped: false };

describe('plugin manifest guard', () => {
  it('accepts a valid manifest', () => {
    expect(isWasmPluginManifest(manifest)).toBe(true);
  });
  it('survives a JSON round-trip', () => {
    expect(isWasmPluginManifest(JSON.parse(JSON.stringify(manifest)) as unknown)).toBe(true);
  });
  it('rejects a manifest with a zero frame budget', () => {
    expect(isWasmPluginManifest({ ...manifest, frameBudgetMs: durMs(0) })).toBe(false);
  });
  it('rejects a manifest with an unknown panel slot kind', () => {
    expect(
      isWasmPluginManifest({ ...manifest, panelSlots: [{ slot: 'modal', title: 'x' }, { slot: 'omnipanel', title: 'y' }] }),
    ).toBe(false);
  });
});

describe('render frame & draw commands', () => {
  it('accepts a valid frame and result', () => {
    expect(isPluginRenderFrame(renderFrame)).toBe(true);
    expect(isPluginRenderResult(renderResult)).toBe(true);
  });
  it('rejects a frame with a non-numeric series', () => {
    expect(isPluginRenderFrame({ ...renderFrame, series: { ticks: ['1.08'] } })).toBe(false);
  });
  it('rejects unknown draw commands', () => {
    expect(isDrawCommand({ kind: 'place-order', x: 0, y: 0 })).toBe(false);
    expect(isDrawCommand({ kind: 'move-to', x: '0', y: 0 })).toBe(false);
  });
});

describe('render-only ABI — zero order shapes (ADR-0005)', () => {
  it('the host ABI exposes no order/trade/credential/network functions', () => {
    for (const fn of WASM_HOST_ABI) {
      expect(FORBIDDEN_ABI_PATTERN.test(fn)).toBe(false);
    }
  });
  it('panel slot kinds and data-need kinds contain no order shapes', () => {
    for (const kind of [...PANEL_SLOT_KINDS, ...PLUGIN_DATA_NEED_KINDS]) {
      expect(FORBIDDEN_ABI_PATTERN.test(kind)).toBe(false);
    }
  });
  it('a valid manifest declares no order-capability fields', () => {
    expect(isWasmPluginManifest(manifest)).toBe(true);
    for (const key of Object.keys(manifest)) {
      expect(FORBIDDEN_ABI_PATTERN.test(key)).toBe(false);
    }
  });

  // Type-level probes: the ABI surface must not accept order capabilities.
  // These compile-time assertions are enforced by `tsc` (typecheck script);
  // if the ABI ever grows such a field, the @ts-expect-error directives
  // below become unused and the build fails.
  it('type-level: manifest rejects an order-placement capability', () => {
    // @ts-expect-error — render-only manifest must never accept placeOrder
    const bad: WasmPluginManifest = { ...manifest, placeOrder: 'buy' };
    expect(bad).toBeDefined();
  });
  it('type-level: data needs reject an order-queue need', () => {
    // @ts-expect-error — render-only data needs must never accept order queues
    const bad: WasmPluginManifest = { ...manifest, dataNeeds: [{ kind: 'order-queue' }] };
    expect(bad).toBeDefined();
  });
  it('type-level: draw commands reject an order dispatch', () => {
    // @ts-expect-error — the draw vocabulary must never include dispatchOrder
    const bad: DrawCommand = { kind: 'dispatch-order', x: 0, y: 0 };
    expect(bad).toBeDefined();
  });
  it('type-level: the host ABI type rejects an order host function', () => {
    // @ts-expect-error — the host function union must never include placeOrder
    const bad = 'place-order' as const satisfies WasmHostFunctionName;
    expect(bad).toBeDefined();
  });
});
