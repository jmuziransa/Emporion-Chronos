/**
 * Market-data contracts (Master Plan §4.4–4.5; DATA_PROVENANCE §2–§4, §7–§8).
 *
 * The tick grammar is versioned and additive; derived values (mid, spread)
 * are never stored. Depth lives in a separate ladder — a sequence gap
 * triggers a full resnapshot, never a guessed merge.
 */
import type {
  DurationMs,
  InstrumentId,
  InstrumentUnits,
  Price,
  TimestampMs,
} from './brands.js';
import {
  isArrayOf,
  isFiniteNumber,
  isNonNegativeInteger,
  isNullable,
  isOneOf,
  isOptional,
  isPositiveNumber,
  isRecord,
  isString,
} from './guards.js';

export const TIMEFRAMES = ['1s', '1m', '5m', '15m', '30m', '1h', '4h', '1d', '1w'] as const;
export type Timeframe = (typeof TIMEFRAMES)[number];

/**
 * Normalized tick (DATA_PROVENANCE §2). `bid`/`ask` are required on
 * two-sided venues and null on last-trade venues. Never store derived
 * values (`mid`, `spread` are computed, not persisted).
 */
export interface NormalizedTick {
  instrument: InstrumentId;
  /** Venue UTC epoch ms plus recorded clock offset. */
  timestamp: TimestampMs;
  /** Platform NTP UTC epoch ms. */
  receiveTs: TimestampMs;
  bid: Price | null;
  ask: Price | null;
  last: Price | null;
  volume: number | null;
  sourceConnectionId: string;
  grammarVersion: number;
}

/** One ladder level of the depth grammar. */
export interface DepthLevel {
  level: number;
  price: Price;
  size: InstrumentUnits;
  sequence: number;
}

/** Depth snapshot — sequence gaps force a full ladder resnapshot. */
export interface DepthSnapshot {
  instrument: InstrumentId;
  sequence: number;
  bids: DepthLevel[];
  asks: DepthLevel[];
}

/**
 * Instrument quality state machine (§4.5, Stage 5):
 * LIVE → DEGRADED → HALTED → RECOVERING, plus QUARANTINED (> 1% reject
 * rate: chart freezes last-good state, alerts fire, screener excludes,
 * copy legs halt, backtester requires explicit ack). Recovery requires
 * evidence (N clean ticks + reconciliation pass).
 */
export const DQ_STATES = ['live', 'degraded', 'quarantined', 'halted', 'recovering'] as const;
export type DqState = (typeof DQ_STATES)[number];

/** Per-instrument data-quality status record. */
export interface DqStatus {
  instrument: InstrumentId;
  state: DqState;
  since: TimestampMs;
  lastGoodTickTs?: TimestampMs;
  /** Staleness badge age at last evaluation. */
  tickAgeMs?: DurationMs;
  /** Reject rate over the trailing window, percent. */
  rejectRatePct?: number;
}

/** How a stored bar came to exist (DATA_PROVENANCE §7). */
export const BAR_FORMATION_PATHS = ['live-rollup', 'backfilled-merge'] as const;
export type BarFormationPath = (typeof BAR_FORMATION_PATHS)[number];

/** A stored OHLCV bar with archive provenance. */
export interface Bar {
  instrument: InstrumentId;
  timeframe: Timeframe;
  openTs: TimestampMs;
  closeTs: TimestampMs;
  open: Price;
  high: Price;
  low: Price;
  close: Price;
  volume: number | null;
  formationPath: BarFormationPath;
  /** Revision state — golden M1 bars are immutable versioned snapshots. */
  revision: number;
}

export function isNormalizedTick(x: unknown): x is NormalizedTick {
  if (!isRecord(x)) return false;
  return (
    isString(x.instrument) &&
    isFiniteNumber(x.timestamp) &&
    isFiniteNumber(x.receiveTs) &&
    isNullable(isFiniteNumber, x.bid) &&
    isNullable(isFiniteNumber, x.ask) &&
    isNullable(isFiniteNumber, x.last) &&
    isNullable(isFiniteNumber, x.volume) &&
    isString(x.sourceConnectionId) &&
    isNonNegativeInteger(x.grammarVersion)
  );
}

export function isDepthLevel(x: unknown): x is DepthLevel {
  if (!isRecord(x)) return false;
  return (
    isNonNegativeInteger(x.level) &&
    isFiniteNumber(x.price) &&
    isPositiveNumber(x.size) &&
    isNonNegativeInteger(x.sequence)
  );
}

export function isDepthSnapshot(x: unknown): x is DepthSnapshot {
  if (!isRecord(x)) return false;
  return (
    isString(x.instrument) &&
    isNonNegativeInteger(x.sequence) &&
    isArrayOf(isDepthLevel, x.bids) &&
    isArrayOf(isDepthLevel, x.asks)
  );
}

export function isDqStatus(x: unknown): x is DqStatus {
  if (!isRecord(x)) return false;
  return (
    isString(x.instrument) &&
    isOneOf(DQ_STATES, x.state) &&
    isFiniteNumber(x.since) &&
    isOptional(isFiniteNumber, x.lastGoodTickTs) &&
    isOptional(isFiniteNumber, x.tickAgeMs) &&
    isOptional(isFiniteNumber, x.rejectRatePct)
  );
}

export function isBar(x: unknown): x is Bar {
  if (!isRecord(x)) return false;
  return (
    isString(x.instrument) &&
    isOneOf(TIMEFRAMES, x.timeframe) &&
    isFiniteNumber(x.openTs) &&
    isFiniteNumber(x.closeTs) &&
    x.openTs < x.closeTs &&
    isFiniteNumber(x.open) &&
    isFiniteNumber(x.high) &&
    isFiniteNumber(x.low) &&
    isFiniteNumber(x.close) &&
    x.high >= x.low &&
    isNullable(isFiniteNumber, x.volume) &&
    isOneOf(BAR_FORMATION_PATHS, x.formationPath) &&
    isNonNegativeInteger(x.revision)
  );
}
