import { describe, expect, it } from 'vitest';
import {
  isCapabilityDeclaration,
  isVenueCalendar,
  VENUE_REGISTRY,
  venueId,
  type CapabilityDeclaration,
  type VenueCalendar,
} from '../src/index.js';

const validCapabilities: CapabilityDeclaration = {
  venueId: venueId('oanda'),
  version: 1,
  orderTypes: ['market', 'limit', 'stop', 'stop-limit'],
  attachedSlTp: true,
  hedging: 'netting',
  nativeOco: false,
  nativeTrailingStops: false,
  partialClose: true,
  reverse: false,
  rateCeilings: { ordersPerMinute: 60 },
  reconciliation: 'declared',
};

const validCalendar: VenueCalendar = {
  venueId: venueId('oanda'),
  sessions: [{ dayOfWeek: 0, openMinuteUtc: 0, closeMinuteUtc: 1440 }],
  holidays: ['2027-01-01'],
};

describe('venue registry', () => {
  it('contains the launch adapter venues and the paper venue', () => {
    for (const id of ['paper-sim', 'oanda', 'alpaca', 'match-trader', 'tradelocker']) {
      expect(VENUE_REGISTRY[id]).toBeDefined();
    }
  });
  it('marks cTrader and DXtrade as demand-gated (D2/D31/D51)', () => {
    expect(VENUE_REGISTRY.ctrader?.demandGated).toBe(true);
    expect(VENUE_REGISTRY.dxtrade?.demandGated).toBe(true);
  });
  it('every entry has a name, asset classes, and its id matches its key', () => {
    for (const [key, info] of Object.entries(VENUE_REGISTRY)) {
      expect(info.id).toBe(key);
      expect(info.name.length).toBeGreaterThan(0);
      expect(info.assetClasses.length).toBeGreaterThan(0);
    }
  });
});

describe('capability declaration guard', () => {
  it('accepts a valid declaration', () => {
    expect(isCapabilityDeclaration(validCapabilities)).toBe(true);
  });
  it('survives a JSON round-trip', () => {
    const roundTripped = JSON.parse(JSON.stringify(validCapabilities)) as unknown;
    expect(isCapabilityDeclaration(roundTripped)).toBe(true);
  });
  it('rejects an unknown order type (unverified = absent)', () => {
    expect(isCapabilityDeclaration({ ...validCapabilities, orderTypes: ['trailing-iceberg'] })).toBe(false);
  });
  it('rejects a negative version', () => {
    expect(isCapabilityDeclaration({ ...validCapabilities, version: -1 })).toBe(false);
  });
  it('rejects a missing rate-ceiling object', () => {
    const { rateCeilings: _rc, ...without } = validCapabilities;
    expect(isCapabilityDeclaration(without)).toBe(false);
  });
});

describe('venue calendar guard', () => {
  it('accepts a valid calendar', () => {
    expect(isVenueCalendar(validCalendar)).toBe(true);
  });
  it('rejects dayOfWeek outside 0-6', () => {
    expect(
      isVenueCalendar({
        ...validCalendar,
        sessions: [{ dayOfWeek: 7, openMinuteUtc: 0, closeMinuteUtc: 1440 }],
      }),
    ).toBe(false);
  });
  it('rejects a non-ISO holiday string', () => {
    expect(isVenueCalendar({ ...validCalendar, holidays: ['Jan 1'] })).toBe(false);
  });
});
