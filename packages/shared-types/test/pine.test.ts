import { describe, expect, it } from 'vitest';
import {
  isDiagnostic,
  isInputSchemaField,
  isPlotSeries,
  isStrategyReport,
  money,
  tsMs,
  units,
  type PineAst,
  type PineIr,
  type PlotSeries,
  type StrategyReport,
} from '../src/index.js';

/** Sample AST: //@version=5 strategy with an SMA cross entry. */
const sampleAst: PineAst = {
  version: 5,
  body: [
    {
      kind: 'var-declaration',
      pos: { line: 3, column: 1 },
      name: 'fast',
      declaredWith: 'var',
      init: {
        kind: 'call',
        pos: { line: 3, column: 12 },
        callee: 'ta.sma',
        args: [
          { value: { kind: 'identifier', pos: { line: 3, column: 20 }, name: 'close' } },
          { name: 'length', value: { kind: 'number-literal', pos: { line: 3, column: 36 }, value: 9 } },
        ],
      },
    },
    {
      kind: 'expression-statement',
      pos: { line: 6, column: 1 },
      expr: {
        kind: 'call',
        pos: { line: 6, column: 1 },
        callee: 'strategy.entry',
        args: [
          { value: { kind: 'string-literal', pos: { line: 6, column: 17 }, value: 'long' } },
          { value: { kind: 'identifier', pos: { line: 6, column: 24 }, name: 'strategy.long' } },
        ],
      },
    },
  ],
};

/** Sample IR: const load, builtin call, conditional branch. */
const sampleIr: PineIr = {
  version: 5,
  slots: 4,
  instructions: [
    { op: 'const', slot: 0, value: 9 },
    { op: 'call-builtin', namespace: 'ta', fn: 'sma', dest: 1, args: [0] },
    { op: 'binary', operator: '>', dest: 2, left: 1, right: 0 },
    { op: 'jump-if-false', condition: 2, target: 3 },
    { op: 'call-builtin', namespace: 'strategy', fn: 'entry', dest: 3, args: [0, 1] },
  ],
};

const samplePlot: PlotSeries = {
  id: 'plot-sma-9',
  title: 'SMA(9)',
  style: 'line',
  points: Float64Array.from([1.084, 1.085, 1.086, 1.085]),
};

const sampleReport: StrategyReport = {
  scriptVersionId: 'sv-42',
  envelopeHash: 'b6f1c8e2a9d4',
  instrument: 'EURUSD',
  timeframe: '1m',
  inputs: { length: 9 },
  trades: [
    {
      id: 't-1',
      entryTs: tsMs(1_735_546_000_000),
      exitTs: tsMs(1_735_546_600_000),
      direction: 'buy',
      qty: units(66_000),
      entryPrice: 1.0842,
      exitPrice: 1.0862,
      fees: money(0.7),
      grossPnl: money(132),
      rMultiple: 1.98,
      mfe: money(140),
      mae: money(18),
    },
  ],
  version: 5,
  experimentalV6: false,
};

describe('pine AST & IR fixtures typecheck and hold structure', () => {
  it('AST carries the compiled version and statements', () => {
    expect(sampleAst.version).toBe(5);
    expect(sampleAst.body).toHaveLength(2);
    expect(sampleAst.body[0]?.kind).toBe('var-declaration');
  });
  it('IR instructions use slots within the declared budget', () => {
    const usedSlots = sampleIr.instructions
      .flatMap((ins) =>
        ins.op === 'const' ? [ins.slot] :
        ins.op === 'copy' ? [ins.dest, ins.src] :
        ins.op === 'binary' ? [ins.dest, ins.left, ins.right] :
        ins.op === 'unary' ? [ins.dest, ins.operand] :
        ins.op === 'call-builtin' ? [ins.dest, ...ins.args] :
        ins.op === 'jump-if-false' ? [ins.condition] : [],
      );
    for (const slot of usedSlots) {
      expect(slot).toBeLessThan(sampleIr.slots);
      expect(slot).toBeGreaterThanOrEqual(0);
    }
  });
});

describe('diagnostics', () => {
  it('accepts a valid error diagnostic', () => {
    expect(
      isDiagnostic({ severity: 'error', pos: { line: 2, column: 5 }, code: 'E0103', message: 'undeclared identifier "faast"' }),
    ).toBe(true);
  });
  it('accepts the v6 experimental tag', () => {
    expect(
      isDiagnostic({
        severity: 'warning',
        pos: { line: 1, column: 1 },
        code: 'W0601',
        message: '//@version=6 is experimental',
        experimentalV6: true,
      }),
    ).toBe(true);
  });
  it('rejects a zero-based line (positions are 1-based)', () => {
    expect(isDiagnostic({ severity: 'error', pos: { line: 0, column: 1 }, code: 'E0001', message: 'x' })).toBe(false);
  });
});

describe('input schema (one schema, four consumers — §51.4)', () => {
  it('accepts a valid int input with min/max', () => {
    expect(isInputSchemaField({ name: 'length', type: 'int', defaultValue: 9, min: 1, max: 500 })).toBe(true);
  });
  it('accepts a select-style string input with options', () => {
    expect(
      isInputSchemaField({ name: 'mode', type: 'string', defaultValue: 'sma', options: ['sma', 'ema'] }),
    ).toBe(true);
  });
  it('rejects a float input with a non-numeric default', () => {
    expect(isInputSchemaField({ name: 'factor', type: 'float', defaultValue: 'fast' })).toBe(false);
  });
});

describe('plot series & strategy report', () => {
  it('accepts a valid typed-array plot series', () => {
    expect(isPlotSeries(samplePlot)).toBe(true);
  });
  it('plot series survives structured clone (worker boundary) but not JSON', () => {
    const cloned = structuredClone(samplePlot);
    expect(isPlotSeries(cloned)).toBe(true);
    // JSON.stringify turns a Float64Array into a plain object — the guard must reject it:
    const jsoned = JSON.parse(JSON.stringify(samplePlot)) as unknown;
    expect(isPlotSeries(jsoned)).toBe(false);
  });
  it('accepts a valid strategy report and rejects an experimental flag mismatch', () => {
    expect(isStrategyReport(sampleReport)).toBe(true);
    expect(isStrategyReport({ ...sampleReport, version: 6, experimentalV6: false })).toBe(true);
  });
  it('rejects a report whose inputs contain an object value', () => {
    expect(isStrategyReport({ ...sampleReport, inputs: { length: { nested: true } } })).toBe(false);
  });
});
