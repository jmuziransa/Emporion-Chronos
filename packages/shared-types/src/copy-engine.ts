/**
 * Copy Engine v2 contracts (Master Plan §7.2, §46, §49; D19/D38/D44/D46).
 *
 * Launch scope: same-broker copying, ≤ 150 ms P95 at up to 50 followers
 * per leader. Cross-venue copy groups follow the leader's venue session;
 * follower fills stamp their own venue clock (D49).
 */
import type {
  DurationMs,
  InstrumentId,
  InstrumentUnits,
  Pct,
  TimestampMs,
} from './brands.js';
import {
  isArrayOf,
  isFiniteNumber,
  isNumberList,
  isOneOf,
  isOptional,
  isPositiveNumber,
  isRecord,
  isString,
  isStringList,
} from './guards.js';

/**
 * Group lifecycle states. Plan names (§7.2: group_forming → active ↔ halted
 * → closed) and the Stage 14 state machine names (ACTIVE/PAUSED/DIVERGED/
 * RESYNCING/STOPPED) unify into one canonical union.
 */
export const COPY_GROUP_STATES = [
  'forming',
  'active',
  'paused',
  'diverged',
  'resyncing',
  'halted',
  'stopped',
  'closed',
] as const;
export type CopyGroupState = (typeof COPY_GROUP_STATES)[number];

export type CopyRole = 'source' | 'follower';

export type SizingMode = 'fixed' | 'ratio' | 'equity-proportional' | 'risk-based';

/** Symbol allow/deny/map filter (§8.1). */
export interface SymbolFilter {
  allow: readonly string[];
  deny: readonly string[];
  /** Destination symbol when the follower uses a different symbol name. */
  map: Readonly<Record<string, string>>;
}

/** Lot refiner — min/max clamp applied after sizing (§8.4). */
export interface LotRefiner {
  minQty: InstrumentUnits;
  maxQty: InstrumentUnits;
}

/** Execution-delay queue shared with the news filter (§8.4). */
export interface ExecutionDelay {
  minMs: DurationMs;
  maxMs: DurationMs;
}

export interface CopySizingConfig {
  mode: SizingMode;
  fixedQty?: InstrumentUnits;
  ratio?: number;
  riskPctPerTrade?: Pct;
}

/**
 * Per-follower risk rails (Table 7). Defaults from §7.2: consecutive-reject
 * halt at 3 rejects in 60 s; slippage divergence flag at 20% of leader
 * spread; auto-pause at 2×.
 */
export interface CopyRiskRails {
  dailyLossLimitPct: Pct;
  maxDrawdownPct: Pct;
  profitTargetLockPct?: Pct;
  maxOpenPositions: number;
  maxOpenRiskPct?: Pct;
  /** Equity protection: halt at −X%. */
  equityProtectionPct?: Pct;
  consecutiveRejectHalt: { rejects: number; windowMs: DurationMs };
  /** Flag when follower slippage exceeds this share of leader spread (0.20 = 20%). */
  slippageDivergenceFlagPctOfSpread: Pct;
  /** Auto-pause when slippage reaches this multiple of leader spread. */
  slippageAutoPauseAtSpreadMultiple: number;
}

/** Full per-follower copy link configuration (planner filters §8.1–8.4). */
export interface CopyLinkConfig {
  groupId: string;
  followerAccountId: string;
  symbolFilter: SymbolFilter;
  magicFilter?: MagicFilter;
  commentFilter?: CommentFilter;
  /** 'inverse' requires explicit confirmation showing the worked implication (§49.13). */
  direction: 'same' | 'inverse';
  /** Restrict copying to the leader's venue session. */
  onlyDuringLeaderSession: boolean;
  lotRefiner: LotRefiner;
  executionDelay: ExecutionDelay;
  sizing: CopySizingConfig;
  riskRails: CopyRiskRails;
}

/** Table 7 defaults. */
export const COPY_RISK_RAILS_DEFAULTS: Readonly<CopyRiskRails> = Object.freeze({
  dailyLossLimitPct: 5 as Pct,
  maxDrawdownPct: 10 as Pct,
  maxOpenPositions: 10,
  consecutiveRejectHalt: { rejects: 3, windowMs: 60_000 as DurationMs },
  slippageDivergenceFlagPctOfSpread: 20 as Pct,
  slippageAutoPauseAtSpreadMultiple: 2,
});

/**
 * Netted shadow: the follower's implied netted position (from leader
 * positions × sizing), kept as the comparison baseline so a hedging leader
 * onto a netting follower closes correctly (§46.5).
 */
export interface NettedShadow {
  instrument: InstrumentId;
  /** Leader netted × sizing — what the follower should hold. */
  targetNet: InstrumentUnits;
  /** What the follower actually holds per venue truth. */
  actualNet: InstrumentUnits;
  /** In-flight delta not yet confirmed by a fill. */
  pending: InstrumentUnits;
  updatedAt: TimestampMs;
}

/** Divergence causes — displayed itemized ("display-not-punish", §46.6). */
export const DIVERGENCE_CAUSE_KINDS = [
  'slippage',
  'missing-fill',
  'quantity-mismatch',
  'price-drift',
  'rejected',
] as const;
export type DivergenceCauseKind = (typeof DIVERGENCE_CAUSE_KINDS)[number];

export interface DivergenceCause {
  kind: DivergenceCauseKind;
  detail: string;
}

export interface DivergenceState {
  state: 'none' | 'flagged' | 'auto-paused';
  causes: readonly DivergenceCause[];
}

export function isSymbolFilter(x: unknown): x is SymbolFilter {
  if (!isRecord(x)) return false;
  return isStringList(x.allow) && isStringList(x.deny) && isRecord(x.map);
}

/** Magic-number filter (MT5 magic numbers). */
export interface MagicFilter {
  allow: readonly number[];
  deny: readonly number[];
}

/** Comment filter (MT5 order comments). */
export interface CommentFilter {
  allow: readonly string[];
  deny: readonly string[];
}

export function isMagicFilter(x: unknown): x is MagicFilter {
  if (!isRecord(x)) return false;
  return isNumberList(x.allow) && isNumberList(x.deny);
}

export function isCommentFilter(x: unknown): x is CommentFilter {
  if (!isRecord(x)) return false;
  return isStringList(x.allow) && isStringList(x.deny);
}

export function isExecutionDelay(x: unknown): x is ExecutionDelay {
  if (!isRecord(x)) return false;
  const { minMs, maxMs } = x;
  return isFiniteNumber(minMs) && isFiniteNumber(maxMs) && minMs <= maxMs;
}

export function isCopyRiskRails(x: unknown): x is CopyRiskRails {
  if (!isRecord(x)) return false;
  const consecutive = x.consecutiveRejectHalt;
  const consecutiveOk =
    isRecord(consecutive) &&
    isFiniteNumber(consecutive.rejects) &&
    isFiniteNumber(consecutive.windowMs);
  return (
    isFiniteNumber(x.dailyLossLimitPct) &&
    isFiniteNumber(x.maxDrawdownPct) &&
    isOptional(isFiniteNumber, x.profitTargetLockPct) &&
    isFiniteNumber(x.maxOpenPositions) &&
    isOptional(isFiniteNumber, x.maxOpenRiskPct) &&
    isOptional(isFiniteNumber, x.equityProtectionPct) &&
    consecutiveOk &&
    isFiniteNumber(x.slippageDivergenceFlagPctOfSpread) &&
    isFiniteNumber(x.slippageAutoPauseAtSpreadMultiple)
  );
}

export function isCopyLinkConfig(x: unknown): x is CopyLinkConfig {
  if (!isRecord(x)) return false;
  const lotRefiner = x.lotRefiner;
  const lotRefinerOk =
    isRecord(lotRefiner) && isPositiveNumber(lotRefiner.minQty) && isPositiveNumber(lotRefiner.maxQty);
  const sizing = x.sizing;
  const sizingOk =
    isRecord(sizing) &&
    isOneOf(['fixed', 'ratio', 'equity-proportional', 'risk-based'], sizing.mode) &&
    isOptional(isPositiveNumber, sizing.fixedQty) &&
    isOptional(isPositiveNumber, sizing.ratio) &&
    isOptional(isFiniteNumber, sizing.riskPctPerTrade);
  return (
    isString(x.groupId) &&
    isString(x.followerAccountId) &&
    isSymbolFilter(x.symbolFilter) &&
    isOptional(isMagicFilter, x.magicFilter) &&
    isOptional(isCommentFilter, x.commentFilter) &&
    isOneOf(['same', 'inverse'], x.direction) &&
    typeof x.onlyDuringLeaderSession === 'boolean' &&
    lotRefinerOk &&
    isExecutionDelay(x.executionDelay) &&
    sizingOk &&
    isCopyRiskRails(x.riskRails)
  );
}

export function isNettedShadow(x: unknown): x is NettedShadow {
  if (!isRecord(x)) return false;
  return (
    isString(x.instrument) &&
    isFiniteNumber(x.targetNet) &&
    isFiniteNumber(x.actualNet) &&
    isFiniteNumber(x.pending) &&
    isFiniteNumber(x.updatedAt)
  );
}

export function isDivergenceCause(x: unknown): x is DivergenceCause {
  return (
    isRecord(x) && isOneOf(DIVERGENCE_CAUSE_KINDS, x.kind) && isString(x.detail)
  );
}

export function isDivergenceState(x: unknown): x is DivergenceState {
  if (!isRecord(x)) return false;
  return (
    isOneOf(['none', 'flagged', 'auto-paused'], x.state) &&
    isArrayOf(isDivergenceCause, x.causes)
  );
}
