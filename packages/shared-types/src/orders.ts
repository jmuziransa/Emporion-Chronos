/**
 * Order contracts (Master Plan §5, Table 15; ADR-0002).
 *
 * Every quantity is in instrument units — never lots (invariant 6). Every
 * intent carries a unique `clientOrderId` generated at formation; the
 * relay's Rail 3 + a DB unique index enforce duplicate protection.
 */
import type {
  Bps,
  DurationMs,
  InstrumentId,
  InstrumentUnits,
  Money,
  Price,
  TimestampMs,
  VenueId,
} from './brands.js';
import type { UnifiedError } from './errors.js';
import { isBoolean, isFiniteNumber, isOneOf, isOptional, isPositiveNumber, isRecord, isString } from './guards.js';

export const ORDER_SIDES = ['buy', 'sell'] as const;
export type OrderSide = (typeof ORDER_SIDES)[number];

export const ORDER_TYPES = ['market', 'limit', 'stop', 'stop-limit', 'bracket'] as const;
export type OrderType = (typeof ORDER_TYPES)[number];

export const TIME_IN_FORCE = ['gtc', 'day', 'ioc', 'fok', 'gtd'] as const;
export type TimeInForce = (typeof TIME_IN_FORCE)[number];

/**
 * Normalized order states (§5.2). `unknown` covers timeouts/disconnects
 * mid-flight — resolved by the reconciler against venue truth, never
 * guessed.
 */
export const ORDER_STATES = [
  'formed',
  'dispatched',
  'working',
  'partially-filled',
  'filled',
  'cancelled',
  'rejected',
  'unknown',
] as const;
export type OrderState = (typeof ORDER_STATES)[number];

/**
 * The eight order-intent surfaces (ADR-0002 invariant 1). Every one of
 * them enters the relay — no surface is allowed to call a venue order
 * endpoint directly.
 */
export const ORDER_SOURCE_KINDS = [
  'manual-ticket',
  'chart-click',
  'drag-modify',
  'pine-strategy',
  'bot',
  'copy-leg',
  'mcp-proposal',
  'competition',
  'replay',
] as const;
export type OrderSourceKind = (typeof ORDER_SOURCE_KINDS)[number];

/** Polymorphic source reference (room/bot/copy/ticket/…). */
export interface OrderSource {
  kind: OrderSourceKind;
  id: string;
}

/**
 * Trailing-stop configuration. `native` declares venue-side support;
 * platform-side emulation (`native: false`) is truth-labeled `emulated`
 * and trails only while the platform is up (tracked in the incident list).
 */
export interface TrailingStopConfig {
  native: boolean;
  trailDistance: Price;
  modifyRateLimitMs: DurationMs;
}

/** An order intent as formed by any surface, before the 7 rails. */
export interface OrderIntent {
  clientOrderId: string;
  venueId: VenueId;
  accountId: string;
  instrument: InstrumentId;
  side: OrderSide;
  type: OrderType;
  /** Instrument units — never lots. */
  qty: InstrumentUnits;
  limitPrice?: Price;
  stopPrice?: Price;
  timeInForce: TimeInForce;
  expireAt?: TimestampMs;
  stopLoss?: Price;
  takeProfit?: Price;
  trailing?: TrailingStopConfig;
  /** Present when this intent is one leg of an OCO pair. */
  ocoGroupId?: string;
  /** OCO truth label: native on the venue, or platform-emulated (§48.10). */
  ocoNative?: boolean;
  source: OrderSource;
  createdAt: TimestampMs;
}

/** Persisted order record (the relay is the writer; `positions` reconciliation never trusts it alone). */
export interface Order {
  clientOrderId: string;
  venueId: VenueId;
  accountId: string;
  instrument: InstrumentId;
  side: OrderSide;
  type: OrderType;
  qty: InstrumentUnits;
  state: OrderState;
  venueOrderId?: string;
  filledQty: InstrumentUnits;
  avgFillPrice?: Price;
  rejection?: UnifiedError;
  createdAt: TimestampMs;
  updatedAt: TimestampMs;
}

/** A single actual fill — recorded one-by-one, never rounded to whole lots (§48.14). */
export interface Fill {
  id: string;
  orderId: string;
  /** Catches venue duplicates via a unique index. */
  venueFillId: string;
  qty: InstrumentUnits;
  price: Price;
  fee: Money;
  slippageBps?: Bps;
  filledAt: TimestampMs;
}

/** An OCO pair: two linked orders, native or emulated (emulated = non-atomic, warned at confirmation). */
export interface OcoPair {
  ocoGroupId: string;
  first: string;
  second: string;
  native: boolean;
}

/** A position as maintained by reconciliation against venue truth. */
export interface Position {
  id: string;
  venueId: VenueId;
  accountId: string;
  instrument: InstrumentId;
  /** Signed instrument units: positive long, negative short. */
  qty: InstrumentUnits;
  avgPrice: Price;
  openedAt: TimestampMs;
  closedAt?: TimestampMs;
  status: 'open' | 'closed';
}

export function isOrderSource(x: unknown): x is OrderSource {
  if (!isRecord(x)) return false;
  return isOneOf(ORDER_SOURCE_KINDS, x.kind) && isString(x.id);
}

export function isTrailingStopConfig(x: unknown): x is TrailingStopConfig {
  if (!isRecord(x)) return false;
  return (
    isBoolean(x.native) &&
    isFiniteNumber(x.trailDistance) &&
    isFiniteNumber(x.modifyRateLimitMs)
  );
}

export function isOrderIntent(x: unknown): x is OrderIntent {
  if (!isRecord(x)) return false;
  return (
    isString(x.clientOrderId) &&
    isString(x.venueId) &&
    isString(x.accountId) &&
    isString(x.instrument) &&
    isOneOf(ORDER_SIDES, x.side) &&
    isOneOf(ORDER_TYPES, x.type) &&
    isPositiveNumber(x.qty) &&
    isOptional(isFiniteNumber, x.limitPrice) &&
    isOptional(isFiniteNumber, x.stopPrice) &&
    isOneOf(TIME_IN_FORCE, x.timeInForce) &&
    isOptional(isFiniteNumber, x.expireAt) &&
    isOptional(isFiniteNumber, x.stopLoss) &&
    isOptional(isFiniteNumber, x.takeProfit) &&
    isOptional(isTrailingStopConfig, x.trailing) &&
    isOptional(isString, x.ocoGroupId) &&
    isOptional(isBoolean, x.ocoNative) &&
    isOrderSource(x.source) &&
    isFiniteNumber(x.createdAt)
  );
}

export function isOrder(x: unknown): x is Order {
  if (!isRecord(x)) return false;
  return (
    isString(x.clientOrderId) &&
    isString(x.venueId) &&
    isString(x.accountId) &&
    isString(x.instrument) &&
    isOneOf(ORDER_SIDES, x.side) &&
    isOneOf(ORDER_TYPES, x.type) &&
    isPositiveNumber(x.qty) &&
    isOneOf(ORDER_STATES, x.state) &&
    isOptional(isString, x.venueOrderId) &&
    isFiniteNumber(x.filledQty) &&
    x.filledQty >= 0 &&
    isOptional(isFiniteNumber, x.avgFillPrice) &&
    isFiniteNumber(x.createdAt) &&
    isFiniteNumber(x.updatedAt)
  );
}

export function isFill(x: unknown): x is Fill {
  if (!isRecord(x)) return false;
  return (
    isString(x.id) &&
    isString(x.orderId) &&
    isString(x.venueFillId) &&
    isPositiveNumber(x.qty) &&
    isFiniteNumber(x.price) &&
    isFiniteNumber(x.fee) &&
    x.fee >= 0 &&
    isOptional(isFiniteNumber, x.slippageBps) &&
    isFiniteNumber(x.filledAt)
  );
}

export function isOcoPair(x: unknown): x is OcoPair {
  if (!isRecord(x)) return false;
  return (
    isString(x.ocoGroupId) && isString(x.first) && isString(x.second) && isBoolean(x.native)
  );
}

export function isPosition(x: unknown): x is Position {
  if (!isRecord(x)) return false;
  return (
    isString(x.id) &&
    isString(x.venueId) &&
    isString(x.accountId) &&
    isString(x.instrument) &&
    isFiniteNumber(x.qty) &&
    x.qty !== 0 &&
    isFiniteNumber(x.avgPrice) &&
    isFiniteNumber(x.openedAt) &&
    isOptional(isFiniteNumber, x.closedAt) &&
    isOneOf(['open', 'closed'], x.status)
  );
}
