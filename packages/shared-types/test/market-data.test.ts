import { describe, expect, it } from 'vitest';
import {
  durMs,
  instrumentId,
  isBar,
  isDepthSnapshot,
  isDqStatus,
  isNormalizedTick,
  price,
  tsMs,
  units,
  type Bar,
  type DepthSnapshot,
  type DqStatus,
  type NormalizedTick,
} from '../src/index.js';

const validTick: NormalizedTick = {
  instrument: instrumentId('EURUSD'),
  timestamp: tsMs(1_735_546_000_000),
  receiveTs: tsMs(1_735_546_000_012),
  bid: price(1.08415),
  ask: price(1.08421),
  last: null,
  volume: null,
  sourceConnectionId: 'conn-oanda-1',
  grammarVersion: 1,
};

const validDepth: DepthSnapshot = {
  instrument: instrumentId('EURUSD'),
  sequence: 882,
  bids: [
    { level: 0, price: price(1.08415), size: units(500_000), sequence: 882 },
    { level: 1, price: price(1.08410), size: units(800_000), sequence: 882 },
  ],
  asks: [
    { level: 0, price: price(1.08421), size: units(600_000), sequence: 882 },
    { level: 1, price: price(1.08426), size: units(900_000), sequence: 882 },
  ],
};

const validBar: Bar = {
  instrument: instrumentId('EURUSD'),
  timeframe: '1m',
  openTs: tsMs(1_735_546_000_000),
  closeTs: tsMs(1_735_546_060_000),
  open: price(1.08400),
  high: price(1.08450),
  low: price(1.08380),
  close: price(1.08420),
  volume: 128,
  formationPath: 'live-rollup',
  revision: 0,
};

const validDq: DqStatus = {
  instrument: instrumentId('EURUSD'),
  state: 'live',
  since: tsMs(1_735_546_000_000),
  tickAgeMs: durMs(120),
  rejectRatePct: 0.1,
};

describe('market-data guards accept valid payloads', () => {
  it('accepts a valid two-sided tick', () => {
    expect(isNormalizedTick(validTick)).toBe(true);
  });
  it('accepts a last-trade venue tick with null bid/ask', () => {
    const lastOnly: NormalizedTick = {
      ...validTick,
      bid: null,
      ask: null,
      last: price(43_100.5),
      volume: 12,
    };
    expect(isNormalizedTick(lastOnly)).toBe(true);
  });
  it('accepts a valid depth snapshot', () => {
    expect(isDepthSnapshot(validDepth)).toBe(true);
  });
  it('accepts a valid bar', () => {
    expect(isBar(validBar)).toBe(true);
  });
  it('accepts a valid DQ status', () => {
    expect(isDqStatus(validDq)).toBe(true);
  });
});

describe('market-data guards reject invalid payloads', () => {
  it('rejects a tick missing receiveTs (platform NTP clock)', () => {
    const { receiveTs: _r, ...withoutReceiveTs } = validTick;
    expect(isNormalizedTick(withoutReceiveTs)).toBe(false);
  });
  it('rejects a tick with a bad grammarVersion', () => {
    expect(isNormalizedTick({ ...validTick, grammarVersion: -1 })).toBe(false);
    expect(isNormalizedTick({ ...validTick, grammarVersion: '1' })).toBe(false);
  });
  it('rejects a tick with undefined bid on a two-sided venue (null is required)', () => {
    const mangled = JSON.parse(JSON.stringify(validTick)) as Record<string, unknown>;
    delete mangled.bid;
    expect(isNormalizedTick(mangled)).toBe(false);
  });
  it('rejects a depth snapshot with a bad level', () => {
    const badLevel = { ...validDepth, bids: [{ level: 0, price: price(1.08), size: units(-1), sequence: 1 }] };
    expect(isDepthSnapshot(badLevel)).toBe(false);
  });
  it('rejects a bar where high < low', () => {
    expect(isBar({ ...validBar, high: price(1.08300), low: price(1.08400) })).toBe(false);
  });
  it('rejects a bar with openTs >= closeTs', () => {
    expect(isBar({ ...validBar, openTs: tsMs(1_735_546_060_000), closeTs: tsMs(1_735_546_000_000) })).toBe(false);
  });
  it('rejects an unknown DQ state', () => {
    expect(isDqStatus({ ...validDq, state: 'mostly-fine' })).toBe(false);
  });
});

describe('market-data serialization', () => {
  it('tick survives a JSON round-trip and still passes the guard', () => {
    const roundTripped = JSON.parse(JSON.stringify(validTick)) as unknown;
    expect(isNormalizedTick(roundTripped)).toBe(true);
  });
  it('depth and bar survive JSON round-trips', () => {
    expect(isDepthSnapshot(JSON.parse(JSON.stringify(validDepth)) as unknown)).toBe(true);
    expect(isBar(JSON.parse(JSON.stringify(validBar)) as unknown)).toBe(true);
  });
});
