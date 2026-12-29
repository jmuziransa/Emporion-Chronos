import { describe, expect, it } from 'vitest';
import {
  isRailRejection,
  isUnifiedError,
  isVenueError,
  RAIL_IDS,
  RAIL_OF_REJECTION,
  RAIL_PIPELINE,
  RAIL_REJECTION_CODES,
  RAIL_REJECTION_REMEDIES,
  VENUE_ERROR_CODES,
  VENUE_ERROR_RETRYABILITY,
  venueId,
  type RailRejection,
  type UnifiedError,
  type VenueError,
} from '../src/index.js';

const validVenueError: VenueError = {
  code: 'insufficient-margin',
  nativeVenueCode: 'OANDA-4',
  message: 'insufficient margin for the requested size',
  venueId: venueId('oanda'),
};

const validRailRejection: RailRejection = {
  railId: 'risk-sizing',
  code: 'daily-loss',
  clientOrderId: 'coid-123',
  remedy: RAIL_REJECTION_REMEDIES['daily-loss'],
};

const validUnified: UnifiedError = { kind: 'rail-rejection', rejection: validRailRejection };

describe('rail pipeline structure', () => {
  it('has exactly 7 rails in the fixed order', () => {
    expect([...RAIL_PIPELINE]).toEqual([
      'auth-scope',
      'kill-switch',
      'idempotency',
      'risk-sizing',
      'dq-session',
      'rate-throttle',
      'signed-dispatch',
    ]);
    expect(RAIL_PIPELINE).toHaveLength(7);
  });
  it('every rejection code maps to a valid rail', () => {
    for (const code of RAIL_REJECTION_CODES) {
      expect(RAIL_IDS).toContain(RAIL_OF_REJECTION[code]);
    }
  });
  it('every rejection code has a non-empty exact remedy', () => {
    for (const code of RAIL_REJECTION_CODES) {
      expect(RAIL_REJECTION_REMEDIES[code].length).toBeGreaterThan(20);
    }
  });
});

describe('venue error retryability matrix (§45.15)', () => {
  it('covers every venue error code', () => {
    expect(new Set(Object.keys(VENUE_ERROR_RETRYABILITY))).toEqual(new Set([...VENUE_ERROR_CODES]));
  });
  it('auth-expired is never auto-retried', () => {
    expect(VENUE_ERROR_RETRYABILITY['auth-expired']).toBe('never-retry');
  });
  it('rate-limited retries after backoff', () => {
    expect(VENUE_ERROR_RETRYABILITY['rate-limited']).toBe('backoff-retry');
  });
  it('unknown goes to manual review (growth queue)', () => {
    expect(VENUE_ERROR_RETRYABILITY.unknown).toBe('manual-review');
  });
});

describe('error guards', () => {
  it('accepts a valid venue error', () => {
    expect(isVenueError(validVenueError)).toBe(true);
  });
  it('rejects a venue error without the native code attached', () => {
    const { nativeVenueCode: _n, ...withoutNative } = validVenueError;
    expect(isVenueError(withoutNative)).toBe(false);
  });
  it('accepts a valid rail rejection', () => {
    expect(isRailRejection(validRailRejection)).toBe(true);
  });
  it('rejects a rail rejection with an unknown rail', () => {
    expect(isRailRejection({ ...validRailRejection, railId: 'rail-8' })).toBe(false);
  });
  it('accepts a unified error and survives JSON round-trip', () => {
    expect(isUnifiedError(validUnified)).toBe(true);
    const roundTripped = JSON.parse(JSON.stringify(validUnified)) as unknown;
    expect(isUnifiedError(roundTripped)).toBe(true);
  });
  it('rejects a unified error of unknown kind', () => {
    expect(isUnifiedError({ kind: 'mystery' })).toBe(false);
  });
  it('venue errors are distinct from rail rejections in the unified shape', () => {
    const asVenue: UnifiedError = { kind: 'venue-error', venueError: validVenueError };
    expect(isUnifiedError(asVenue)).toBe(true);
    expect(isUnifiedError({ kind: 'rail-rejection', venueError: validVenueError })).toBe(false);
  });
});
