/**
 * Pine engine contracts (Master Plan §8.1; D4).
 *
 * One editor, no version banner: the compiler reads //@version=5 or
 * //@version=6 from source; v6 is tagged experimental in diagnostics and
 * backtest envelopes. The engine runs strictly inside a Web Worker —
 * outward messages carry typed arrays (Float64Array etc.), never DOM
 * objects.
 */
import type { InstrumentUnits, Money, TimestampMs } from './brands.js';
import type { OrderSide } from './orders.js';
import { isArrayOf, isFiniteNumber, isOneOf, isOptional, isRecord, isString } from './guards.js';

export type PineVersion = 5 | 6;

/** Source position (1-based line/column). */
export interface SourcePos {
  line: number;
  column: number;
}

/** Diagnostics tag //@version=6 as experimental (D4). */
export interface Diagnostic {
  severity: 'error' | 'warning' | 'info';
  pos: SourcePos;
  /** Stable diagnostic code, e.g. 'E0103'. */
  code: string;
  message: string;
  /** Present when the diagnostic concerns an experimental v6 feature. */
  experimentalV6?: boolean;
}

export type PineValueType =
  | 'int'
  | 'float'
  | 'bool'
  | 'string'
  | 'color'
  | 'line'
  | 'label'
  | 'box'
  | 'table'
  | 'array'
  | 'matrix'
  | 'map';

export type PineQualifier = 'const' | 'input' | 'simple' | 'series';

export interface PineType {
  value: PineValueType;
  qualifier?: PineQualifier;
  /** Element type for array/matrix/map. */
  element?: PineValueType;
}

export interface PineParam {
  name: string;
  typeAnnotation?: PineType;
  defaultValue?: PineExpression;
}

export interface PineArgument {
  /** Present for named arguments: ta.sma(len = 14). */
  name?: string;
  value: PineExpression;
}

export type BinaryOperator =
  | '+' | '-' | '*' | '/' | '%'
  | '==' | '!=' | '<' | '>' | '<=' | '>='
  | 'and' | 'or';

export type UnaryOperator = '-' | '+' | 'not';

export type PineExpression =
  | { kind: 'number-literal'; pos: SourcePos; value: number }
  | { kind: 'string-literal'; pos: SourcePos; value: string }
  | { kind: 'bool-literal'; pos: SourcePos; value: boolean }
  | { kind: 'color-literal'; pos: SourcePos; value: string }
  | { kind: 'identifier'; pos: SourcePos; name: string }
  | { kind: 'binary-op'; pos: SourcePos; op: BinaryOperator; left: PineExpression; right: PineExpression }
  | { kind: 'unary-op'; pos: SourcePos; op: UnaryOperator; operand: PineExpression }
  | { kind: 'ternary'; pos: SourcePos; condition: PineExpression; thenExpr: PineExpression; elseExpr: PineExpression }
  | { kind: 'call'; pos: SourcePos; callee: string; args: PineArgument[] }
  | { kind: 'history-ref'; pos: SourcePos; series: PineExpression; offset: PineExpression }
  | { kind: 'member-access'; pos: SourcePos; object: PineExpression; member: string };

export type PineStatement =
  | { kind: 'var-declaration'; pos: SourcePos; name: string; declaredWith: 'var' | 'varip' | ''; typeAnnotation?: PineType; init: PineExpression }
  | { kind: 'assignment'; pos: SourcePos; name: string; op: '=' | ':=' | '+=' | '-=' | '*=' | '/=' | '%='; value: PineExpression }
  | { kind: 'if'; pos: SourcePos; condition: PineExpression; then: PineStatement[]; else?: PineStatement[] }
  | { kind: 'for'; pos: SourcePos; loopVar: string; from: PineExpression; to: PineExpression; step?: PineExpression; body: PineStatement[] }
  | { kind: 'while'; pos: SourcePos; condition: PineExpression; body: PineStatement[] }
  | { kind: 'function-declaration'; pos: SourcePos; name: string; params: PineParam[]; returnType?: PineType; body: PineStatement[] }
  | { kind: 'expression-statement'; pos: SourcePos; expr: PineExpression };

export interface PineAst {
  version: PineVersion;
  body: PineStatement[];
}

/** Builtin namespaces implemented by the engine (§13 Stage 9). */
export const BUILTIN_NAMESPACES = [
  'ta',
  'math',
  'str',
  'array',
  'request',
  'strategy',
  'plot',
  'alert',
  'color',
  'input',
  'time',
] as const;
export type BuiltinNamespace = (typeof BUILTIN_NAMESPACES)[number];

/** IR slot index (register-style). */
export type IrSlot = number;

export type IrInstruction =
  | { op: 'const'; slot: IrSlot; value: number | string | boolean | null }
  | { op: 'copy'; dest: IrSlot; src: IrSlot }
  | { op: 'binary'; operator: BinaryOperator; dest: IrSlot; left: IrSlot; right: IrSlot }
  | { op: 'unary'; operator: UnaryOperator; dest: IrSlot; operand: IrSlot }
  | { op: 'call-builtin'; namespace: BuiltinNamespace; fn: string; dest: IrSlot; args: IrSlot[] }
  | { op: 'jump'; target: number }
  | { op: 'jump-if-false'; condition: IrSlot; target: number };

export interface PineIr {
  version: PineVersion;
  /** Number of slots the program allocates. */
  slots: number;
  instructions: IrInstruction[];
}

/** One input schema entry — a single schema drives four consumers (§51.4). */
export interface InputSchemaField {
  name: string;
  type: 'int' | 'float' | 'bool' | 'string' | 'source' | 'timeframe';
  defaultValue: number | string | boolean;
  min?: number;
  max?: number;
  options?: readonly string[];
}

export const PLOT_STYLES = ['line', 'histogram', 'area', 'columns', 'circles', 'cross'] as const;
export type PlotStyle = (typeof PLOT_STYLES)[number];

/** Output series from a worker run — typed arrays, never DOM objects (§51.7). */
export interface PlotSeries {
  id: string;
  title: string;
  style: PlotStyle;
  points: Float64Array;
}

/** A strategy trade in a StrategyReport. */
export interface StrategyTrade {
  id: string;
  entryTs: TimestampMs;
  exitTs: TimestampMs;
  direction: OrderSide;
  qty: InstrumentUnits;
  entryPrice: number;
  exitPrice: number;
  fees: Money;
  grossPnl: Money;
  rMultiple: number;
  /** Maximum favorable / adverse excursion, account currency. */
  mfe: Money;
  mae: Money;
}

/** Backtest/worker strategy report — carries the run envelope hash for reproducibility (§52.1). */
export interface StrategyReport {
  scriptVersionId: string;
  envelopeHash: string;
  instrument: string;
  timeframe: string;
  inputs: Readonly<Record<string, number | string | boolean>>;
  trades: readonly StrategyTrade[];
  version: PineVersion;
  /** True when compiled from experimental //@version=6 source. */
  experimentalV6: boolean;
}

export function isSourcePos(x: unknown): x is SourcePos {
  return (
    isRecord(x) &&
    isFiniteNumber(x.line) &&
    isFiniteNumber(x.column) &&
    x.line >= 1 &&
    x.column >= 1
  );
}

export function isDiagnostic(x: unknown): x is Diagnostic {
  if (!isRecord(x)) return false;
  return (
    isOneOf(['error', 'warning', 'info'], x.severity) &&
    isSourcePos(x.pos) &&
    isString(x.code) &&
    isString(x.message) &&
    isOptional((v) => v === true, x.experimentalV6)
  );
}

export function isInputSchemaField(x: unknown): x is InputSchemaField {
  if (!isRecord(x)) return false;
  if (!isString(x.name) || !isOneOf(['int', 'float', 'bool', 'string', 'source', 'timeframe'], x.type)) {
    return false;
  }
  // The default must match the declared type — one schema drives four consumers (§51.4).
  const defaultValueOk =
    (x.type === 'int' || x.type === 'float')
      ? isFiniteNumber(x.defaultValue)
      : x.type === 'bool'
        ? typeof x.defaultValue === 'boolean'
        : isString(x.defaultValue);
  const optionsOk = isOptional(
    (o) => Array.isArray(o) && o.every(isString),
    x.options,
  );
  return defaultValueOk && isOptional(isFiniteNumber, x.min) && isOptional(isFiniteNumber, x.max) && optionsOk;
}

export function isPlotSeries(x: unknown): x is PlotSeries {
  if (!isRecord(x)) return false;
  return (
    isString(x.id) &&
    isString(x.title) &&
    isOneOf(PLOT_STYLES, x.style) &&
    x.points instanceof Float64Array
  );
}

export function isStrategyTrade(x: unknown): x is StrategyTrade {
  if (!isRecord(x)) return false;
  return (
    isString(x.id) &&
    isFiniteNumber(x.entryTs) &&
    isFiniteNumber(x.exitTs) &&
    isOneOf(['buy', 'sell'], x.direction) &&
    isFiniteNumber(x.qty) &&
    isFiniteNumber(x.entryPrice) &&
    isFiniteNumber(x.exitPrice) &&
    isFiniteNumber(x.fees) &&
    isFiniteNumber(x.grossPnl) &&
    isFiniteNumber(x.rMultiple) &&
    isFiniteNumber(x.mfe) &&
    isFiniteNumber(x.mae)
  );
}

export function isStrategyReport(x: unknown): x is StrategyReport {
  if (!isRecord(x)) return false;
  const inputsOk =
    isRecord(x.inputs) &&
    Object.values(x.inputs).every(
      (v) => isFiniteNumber(v) || isString(v) || typeof v === 'boolean',
    );
  return (
    isString(x.scriptVersionId) &&
    isString(x.envelopeHash) &&
    isString(x.instrument) &&
    isString(x.timeframe) &&
    inputsOk &&
    isArrayOf(isStrategyTrade, x.trades) &&
    (x.version === 5 || x.version === 6) &&
    typeof x.experimentalV6 === 'boolean'
  );
}
