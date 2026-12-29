/**
 * Venue contracts (Master Plan §5.4, §6.1; verified venue table).
 *
 * All venue traffic enters through the 8-surface adapter contract + DQ
 * layer. New prop/CFD accounts default read-only and manual until the user
 * attests api_enabled / bots_allowed / copying_allowed (§44.2/§44.8).
 */
import { venueId, type InstrumentId, type VenueId } from './brands.js';
import { ORDER_TYPES, type OrderType } from './orders.js';
import { isBoolean, isFiniteNumber, isOneOf, isOptional, isPositiveNumber, isRecord, isString } from './guards.js';

export type AssetClass = 'fx' | 'cfd' | 'equities' | 'crypto' | 'futures' | 'options';

/** Static venue registry entry. */
export interface VenueInfo {
  id: VenueId;
  name: string;
  assetClasses: readonly AssetClass[];
  /** Prop/CFD family venues behind the demand gate (50 attempts/90d OR ≥10 funded). */
  demandGated?: boolean;
  /** Build order / priority per the adapter roadmap. */
  buildOrder?: string;
}

/**
 * Registry of verified venues (§5.4). cTrader and DXtrade are demand-gated
 * (D2/D31/D51); Match-Trader is built first, TradeLocker second.
 */
export const VENUE_REGISTRY: Readonly<Record<string, VenueInfo>> = Object.freeze({
  'paper-sim': { id: venueId('paper-sim'), name: 'Paper / Sim (platform)', assetClasses: ['fx', 'cfd', 'equities', 'crypto'], buildOrder: 'Stage 8 (paper-everywhere default venue)' },
  oanda: { id: venueId('oanda'), name: 'OANDA (v20 REST/stream)', assetClasses: ['fx'], buildOrder: 'Stage 8' },
  alpaca: { id: venueId('alpaca'), name: 'Alpaca (paper + live)', assetClasses: ['equities'], buildOrder: 'Stage 8' },
  'match-trader': { id: venueId('match-trader'), name: 'Match-Trader (Trader API)', assetClasses: ['cfd'], buildOrder: 'Stage 13 — Priority 1 prop/CFD' },
  tradelocker: { id: venueId('tradelocker'), name: 'TradeLocker (REST + JWT + Socket.IO)', assetClasses: ['cfd'], buildOrder: 'Stage 13 — Priority 2 (Phase 2 back half)' },
  ctrader: { id: venueId('ctrader'), name: 'cTrader (OpenApi, Protobuf over TLS)', assetClasses: ['cfd'], demandGated: true, buildOrder: 'Stage 13 — demand-gated (Phase 2b)' },
  dxtrade: { id: venueId('dxtrade'), name: 'DXtrade (REST + mandatory Push API)', assetClasses: ['cfd'], demandGated: true, buildOrder: 'Stage 13 — demand-gated (Phase 2b)' },
  'interactive-brokers': { id: venueId('interactive-brokers'), name: 'Interactive Brokers (TWS/Client Portal)', assetClasses: ['equities', 'futures', 'options'], buildOrder: 'Stage 13' },
  binance: { id: venueId('binance'), name: 'Binance (spot/perps)', assetClasses: ['crypto'], buildOrder: 'Stage 13' },
  hyperliquid: { id: venueId('hyperliquid'), name: 'Hyperliquid (on-chain perps)', assetClasses: ['crypto'], buildOrder: 'Stage 13' },
  bybit: { id: venueId('bybit'), name: 'Bybit', assetClasses: ['crypto'], buildOrder: 'Stage 13 (ccxt)' },
  mt5: { id: venueId('mt5'), name: 'MetaTrader 5 fleet (Windows bridge)', assetClasses: ['fx', 'cfd'], buildOrder: 'Stage 14 (bridge + fleet)' },
  'capital-com': { id: venueId('capital-com'), name: 'Capital.com (REST, CFDs)', assetClasses: ['cfd'], buildOrder: 'later phase' },
  topstep: { id: venueId('topstep'), name: 'Topstep (ProjectX)', assetClasses: ['futures'], buildOrder: 'later phase (broker-sdk + prop-firm-sim)' },
});

export type HedgingMode = 'hedging' | 'netting' | 'both';

/** Declared rate ceilings that drive load-shedding order. */
export interface RateCeilings {
  ordersPerMinute?: number;
  requestsPerMinute?: number;
}

/**
 * Capability declaration — surface 8 of the adapter contract (§6.1): a
 * versioned JSON block that drives the ticket's "disable-and-say-why".
 * Rule: unverified = absent — every capability claim must be verified
 * against a demo/firm environment before being declared (§44.9).
 */
export interface CapabilityDeclaration {
  venueId: VenueId;
  version: number;
  orderTypes: readonly OrderType[];
  /** Attached SL/TP on entry orders. */
  attachedSlTp: boolean;
  hedging: HedgingMode;
  /** Native OCO support; false ⇒ platform emulates with two working orders. */
  nativeOco: boolean;
  /** Native server-side trailing stops; false ⇒ platform-side emulation. */
  nativeTrailingStops: boolean;
  partialClose: boolean;
  reverse: boolean;
  rateCeilings: RateCeilings;
  /** Surface 7: native reconcile call declared, or reconstructed from positions+history (inferred). */
  reconciliation: 'declared' | 'inferred';
}

/** A per-venue trading session (no global trading day — D47/D50). */
export interface TradingSession {
  /** 0 = Sunday … 6 = Saturday. */
  dayOfWeek: number;
  openMinuteUtc: number;
  closeMinuteUtc: number;
}

/** Per-venue session & holiday calendar. */
export interface VenueCalendar {
  venueId: VenueId;
  instrument?: InstrumentId;
  sessions: readonly TradingSession[];
  /** ISO date strings (YYYY-MM-DD). */
  holidays: readonly string[];
}

export function isCapabilityDeclaration(x: unknown): x is CapabilityDeclaration {
  if (!isRecord(x)) return false;
  const orderTypesOk = Array.isArray(x.orderTypes) && x.orderTypes.every((t) => isOneOf(ORDER_TYPES, t));
  const rateCeilingsOk =
    isRecord(x.rateCeilings) &&
    isOptional(isPositiveNumber, x.rateCeilings.ordersPerMinute) &&
    isOptional(isPositiveNumber, x.rateCeilings.requestsPerMinute);
  return (
    isString(x.venueId) &&
    isFiniteNumber(x.version) &&
    Number.isInteger(x.version) &&
    x.version >= 1 &&
    orderTypesOk &&
    isBoolean(x.attachedSlTp) &&
    isOneOf(['hedging', 'netting', 'both'], x.hedging) &&
    isBoolean(x.nativeOco) &&
    isBoolean(x.nativeTrailingStops) &&
    isBoolean(x.partialClose) &&
    isBoolean(x.reverse) &&
    rateCeilingsOk &&
    isOneOf(['declared', 'inferred'], x.reconciliation)
  );
}

export function isVenueCalendar(x: unknown): x is VenueCalendar {
  if (!isRecord(x)) return false;
  const sessionOk = (s: unknown) =>
    isRecord(s) &&
    isFiniteNumber(s.dayOfWeek) &&
    s.dayOfWeek >= 0 &&
    s.dayOfWeek <= 6 &&
    isFiniteNumber(s.openMinuteUtc) &&
    isFiniteNumber(s.closeMinuteUtc);
  const isoDate = (d: unknown) => isString(d) && /^\d{4}-\d{2}-\d{2}$/.test(d);
  return (
    isString(x.venueId) &&
    isOptional(isString, x.instrument) &&
    Array.isArray(x.sessions) &&
    x.sessions.every(sessionOk) &&
    Array.isArray(x.holidays) &&
    x.holidays.every(isoDate)
  );
}
