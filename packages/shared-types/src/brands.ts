/**
 * Branded primitives for unit-critical quantities.
 *
 * Rationale (Master Plan §45.12, ADR-0001 invariant 6): internal order
 * quantities, positions, fills, divergence, and risk math are expressed
 * strictly in instrument units — never lots. Lot conversion lives in
 * instrument metadata for display and venue wire encoding only. Branding
 * turns a lots/units or price/money mix-up into a compile-time error
 * instead of a production incident. Brands are erased at runtime: on the
 * wire these are plain numbers/strings.
 */
export type Brand<T, B extends string> = T & { readonly __brand: B };

export type Price = Brand<number, 'Price'>;
export type InstrumentUnits = Brand<number, 'InstrumentUnits'>;
export type Lots = Brand<number, 'Lots'>;
export type Money = Brand<number, 'Money'>;
export type Pct = Brand<number, 'Pct'>;
export type Bps = Brand<number, 'Bps'>;
export type TimestampMs = Brand<number, 'TimestampMs'>;
export type DurationMs = Brand<number, 'DurationMs'>;
export type InstrumentId = Brand<string, 'InstrumentId'>;
export type VenueId = Brand<string, 'VenueId'>;
export type VenueSymbolId = Brand<string, 'VenueSymbolId'>;

/**
 * Boundary constructors. Cast at untrusted-input parse boundaries only;
 * never sprinkle casts through business logic.
 */
export const price = (v: number): Price => v as Price;
export const units = (v: number): InstrumentUnits => v as InstrumentUnits;
export const lots = (v: number): Lots => v as Lots;
export const money = (v: number): Money => v as Money;
export const pct = (v: number): Pct => v as Pct;
export const bps = (v: number): Bps => v as Bps;
export const tsMs = (v: number): TimestampMs => v as TimestampMs;
export const durMs = (v: number): DurationMs => v as DurationMs;
export const instrumentId = (v: string): InstrumentId => v as InstrumentId;
export const venueId = (v: string): VenueId => v as VenueId;
export const venueSymbol = (v: string): VenueSymbolId => v as VenueSymbolId;
