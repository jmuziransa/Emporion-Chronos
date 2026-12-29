/**
 * Unified error taxonomy (Master Plan §45.15, §48.9; ADR-0002).
 *
 * Two distinct families, kept visually distinct in the UI:
 *  - Rail rejections: the relay's own 7-rail pipeline refused the intent.
 *    Each code carries an exact remedy.
 *  - Venue errors: the venue refused after dispatch. Always keep the native
 *    venue code attached.
 */
import type { VenueId } from './brands.js';
import { isOneOf, isRecord, isString } from './guards.js';

/**
 * The 7 fixed rails, in pipeline order (ADR-0002). The array order IS the
 * execution order — do not reorder.
 */
export const RAIL_IDS = [
  'auth-scope',
  'kill-switch',
  'idempotency',
  'risk-sizing',
  'dq-session',
  'rate-throttle',
  'signed-dispatch',
] as const;

export type RailId = (typeof RAIL_IDS)[number];

/** Fixed pipeline order, Rail 1 → Rail 7. */
export const RAIL_PIPELINE: readonly RailId[] = RAIL_IDS;

/** Normalized venue-side error codes (native code always attached). */
export const VENUE_ERROR_CODES = [
  'insufficient-margin',
  'market-closed',
  'invalid-price',
  'invalid-size',
  'rate-limited',
  'auth-expired',
  'duplicate-rejected',
  'venue-rule',
  'unknown',
] as const;

export type VenueErrorCode = (typeof VENUE_ERROR_CODES)[number];

/**
 * Rail-side rejection catalog with exact remedies (§5.3). The first seven
 * codes are the §5.3 catalog; 'drawdown-halt' and 'notional-cap' complete
 * Rail 4's declared checks (D18 presets: 5% daily loss / 10% total
 * drawdown halt; notional caps).
 */
export const RAIL_REJECTION_CODES = [
  'allowlist',
  'position-cap',
  'daily-loss',
  'drawdown-halt',
  'notional-cap',
  'duplicate',
  'hours',
  'order-ceiling',
  'kill-switch',
] as const;

export type RailRejectionCode = (typeof RAIL_REJECTION_CODES)[number];

/** Exact remedy for every rail rejection (§48.9 "distinct catalog with exact remedy"). */
export const RAIL_REJECTION_REMEDIES: Record<RailRejectionCode, string> = {
  allowlist:
    'Enable the venue-instrument for this account. Exits remain always allowed — the rail never traps positions.',
  'position-cap':
    'Max open positions per account reached — close a position or raise the account cap.',
  'daily-loss':
    'Daily-loss cutoff reached (default 5% daily, user-overridable). Exits remain allowed; reset requires an audited acknowledgment plus cooldown.',
  'drawdown-halt':
    'Total-drawdown halt reached (default 10%, user-overridable). Exits remain allowed; reset requires an audited acknowledgment plus cooldown.',
  'notional-cap':
    'Order notional exceeds the account notional cap — reduce size.',
  duplicate:
    'This client_order_id was already submitted. If the intent is genuinely new, resubmit with a new id.',
  hours:
    'Instrument is outside its per-venue session or holiday calendar — wait for the market to open (crypto runs 24/7; there is no global trading day).',
  'order-ceiling':
    'Orders-per-day ceiling reached (runaway-bot backstop, counted once per intent). Investigate the submitting strategy/bot.',
  'kill-switch':
    'A kill switch is active at account, venue, or platform level. Lifting the platform-level switch requires the two-person rule.',
};

/** Which rail produces which rejection code. */
export const RAIL_OF_REJECTION: Record<RailRejectionCode, RailId> = {
  allowlist: 'auth-scope',
  'position-cap': 'auth-scope',
  'daily-loss': 'risk-sizing',
  'drawdown-halt': 'risk-sizing',
  'notional-cap': 'risk-sizing',
  duplicate: 'idempotency',
  hours: 'dq-session',
  'order-ceiling': 'rate-throttle',
  'kill-switch': 'kill-switch',
};

/** Retryability of normalized venue errors. */
export type Retryability = 'never-retry' | 'backoff-retry' | 'manual-review';

/**
 * Venue error retryability matrix (§45.15). `auth-expired` is never
 * auto-retried; `duplicate-rejected` is an S3 finding (the relay missed it
 * first); `unknown` feeds the growth queue.
 */
export const VENUE_ERROR_RETRYABILITY: Record<VenueErrorCode, Retryability> = {
  'insufficient-margin': 'never-retry',
  'market-closed': 'never-retry',
  'invalid-price': 'never-retry',
  'invalid-size': 'never-retry',
  'rate-limited': 'backoff-retry',
  'auth-expired': 'never-retry',
  'duplicate-rejected': 'never-retry',
  'venue-rule': 'never-retry',
  unknown: 'manual-review',
};

/** A normalized venue-side error. The native venue code is always attached. */
export interface VenueError {
  code: VenueErrorCode;
  nativeVenueCode: string;
  message: string;
  venueId: VenueId;
}

/** A rail-side rejection: which rail, which catalog code, which remedy. */
export interface RailRejection {
  railId: RailId;
  code: RailRejectionCode;
  clientOrderId: string;
  remedy: string;
}

/** The unified error shape surfaced to clients and logs. */
export type UnifiedError =
  | { kind: 'rail-rejection'; rejection: RailRejection }
  | { kind: 'venue-error'; venueError: VenueError }
  | { kind: 'internal'; component: string; message: string; retryability: Retryability };

export function isVenueError(x: unknown): x is VenueError {
  if (!isRecord(x)) return false;
  return (
    isOneOf(VENUE_ERROR_CODES, x.code) &&
    isString(x.nativeVenueCode) &&
    isString(x.message) &&
    isString(x.venueId)
  );
}

export function isRailRejection(x: unknown): x is RailRejection {
  if (!isRecord(x)) return false;
  return (
    isOneOf(RAIL_IDS, x.railId) &&
    isOneOf(RAIL_REJECTION_CODES, x.code) &&
    isString(x.clientOrderId) &&
    isString(x.remedy)
  );
}

export function isUnifiedError(x: unknown): x is UnifiedError {
  if (!isRecord(x)) return false;
  if (x.kind === 'rail-rejection') return isRailRejection(x.rejection);
  if (x.kind === 'venue-error') return isVenueError(x.venueError);
  if (x.kind === 'internal') {
    return (
      isString(x.component) && isString(x.message) && isOneOf(['never-retry', 'backoff-retry', 'manual-review'], x.retryability)
    );
  }
  return false;
}
