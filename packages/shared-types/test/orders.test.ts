import { describe, expect, it } from 'vitest';
import {
  bps,
  durMs,
  instrumentId,
  isFill,
  isOcoPair,
  isOrder,
  isOrderIntent,
  isPosition,
  isTrailingStopConfig,
  money,
  price,
  tsMs,
  units,
  venueId,
  type Fill,
  type OcoPair,
  type Order,
  type OrderIntent,
  type Position,
} from '../src/index.js';

const validIntent: OrderIntent = {
  clientOrderId: 'coid-123',
  venueId: venueId('oanda'),
  accountId: 'acct-1',
  instrument: instrumentId('EURUSD'),
  side: 'buy',
  type: 'limit',
  qty: units(66_000),
  limitPrice: price(1.0842),
  timeInForce: 'gtc',
  stopLoss: price(1.0692),
  takeProfit: price(1.1100),
  source: { kind: 'manual-ticket', id: 'ticket-9' },
  createdAt: tsMs(1_735_546_000_000),
};

const validFill: Fill = {
  id: 'fill-1',
  orderId: 'coid-123',
  venueFillId: 'vf-77',
  qty: units(66_000),
  price: price(1.0843),
  fee: money(0.35),
  slippageBps: bps(0.9),
  filledAt: tsMs(1_735_546_000_400),
};

const validOco: OcoPair = { ocoGroupId: 'oco-1', first: 'a', second: 'b', native: false };

const validOrder: Order = {
  clientOrderId: 'coid-123',
  venueId: venueId('oanda'),
  accountId: 'acct-1',
  instrument: instrumentId('EURUSD'),
  side: 'buy',
  type: 'limit',
  qty: units(66_000),
  state: 'working',
  filledQty: units(0),
  createdAt: tsMs(1_735_546_000_000),
  updatedAt: tsMs(1_735_546_000_100),
};

const validPosition: Position = {
  id: 'pos-1',
  venueId: venueId('oanda'),
  accountId: 'acct-1',
  instrument: instrumentId('EURUSD'),
  qty: units(66_000),
  avgPrice: price(1.0843),
  openedAt: tsMs(1_735_546_000_000),
  status: 'open',
};

describe('order guards accept valid payloads', () => {
  it('accepts a valid OrderIntent', () => {
    expect(isOrderIntent(validIntent)).toBe(true);
  });
  it('accepts a valid Fill', () => {
    expect(isFill(validFill)).toBe(true);
  });
  it('accepts a valid OcoPair', () => {
    expect(isOcoPair(validOco)).toBe(true);
  });
  it('accepts a valid Order', () => {
    expect(isOrder(validOrder)).toBe(true);
  });
  it('accepts a valid Position', () => {
    expect(isPosition(validPosition)).toBe(true);
  });
  it('accepts a valid trailing config', () => {
    expect(
      isTrailingStopConfig({ native: false, trailDistance: price(0.0015), modifyRateLimitMs: durMs(250) }),
    ).toBe(true);
  });
});

describe('order guards reject invalid payloads', () => {
  it('rejects non-objects', () => {
    expect(isOrderIntent(null)).toBe(false);
    expect(isOrderIntent('nope')).toBe(false);
    expect(isOrderIntent(42)).toBe(false);
  });
  it('rejects an intent missing qty', () => {
    const { qty: _qty, ...withoutQty } = validIntent;
    expect(isOrderIntent(withoutQty)).toBe(false);
  });
  it('rejects a non-positive qty (instrument units must be > 0)', () => {
    expect(isOrderIntent({ ...validIntent, qty: units(0) })).toBe(false);
    expect(isOrderIntent({ ...validIntent, qty: units(-5) })).toBe(false);
  });
  it('rejects an unknown side / type / timeInForce / state', () => {
    expect(isOrderIntent({ ...validIntent, side: 'hold' })).toBe(false);
    expect(isOrderIntent({ ...validIntent, type: 'iceberg' })).toBe(false);
    expect(isOrderIntent({ ...validIntent, timeInForce: 'yolo' })).toBe(false);
    expect(isOrder({ ...validOrder, state: 'sorta-working' })).toBe(false);
  });
  it('rejects an intent with an unknown source surface', () => {
    expect(isOrderIntent({ ...validIntent, source: { kind: 'carrier-pigeon', id: 'x' } })).toBe(false);
  });
  it('rejects a fill with a non-finite price', () => {
    expect(isFill({ ...validFill, price: Number.NaN })).toBe(false);
  });
  it('rejects a fill with a negative fee', () => {
    expect(isFill({ ...validFill, fee: money(-1) })).toBe(false);
  });
  it('rejects a flat (zero-qty) position', () => {
    expect(isPosition({ ...validPosition, qty: units(0) })).toBe(false);
  });
});

describe('order payload serialization', () => {
  it('survives a JSON round-trip and still passes the guard', () => {
    const roundTripped = JSON.parse(JSON.stringify(validIntent)) as unknown;
    expect(isOrderIntent(roundTripped)).toBe(true);
    const fillRound = JSON.parse(JSON.stringify(validFill)) as unknown;
    expect(isFill(fillRound)).toBe(true);
    const ocoRound = JSON.parse(JSON.stringify(validOco)) as unknown;
    expect(isOcoPair(ocoRound)).toBe(true);
    const posRound = JSON.parse(JSON.stringify(validPosition)) as unknown;
    expect(isPosition(posRound)).toBe(true);
  });
  it('rejects a JSON-mangled intent (wrong field type)', () => {
    const mangled = JSON.parse(JSON.stringify(validIntent)) as Record<string, unknown>;
    mangled.qty = '66000';
    expect(isOrderIntent(mangled)).toBe(false);
  });
});
