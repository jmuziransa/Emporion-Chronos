/**
 * Runtime type-guard helpers — the only runtime code in this package:
 * pure functions, zero dependencies. Every wire type exported from this
 * package carries a hand-written guard so services can reject invalid
 * payloads at their boundaries without pulling in a schema library.
 */
export function isRecord(x: unknown): x is Record<string, unknown> {
  return typeof x === 'object' && x !== null && !Array.isArray(x);
}

export const isString = (x: unknown): x is string => typeof x === 'string';

export const isFiniteNumber = (x: unknown): x is number =>
  typeof x === 'number' && Number.isFinite(x);

export const isPositiveNumber = (x: unknown): x is number =>
  isFiniteNumber(x) && x > 0;

export const isNonNegativeInteger = (x: unknown): x is number =>
  isFiniteNumber(x) && Number.isInteger(x) && x >= 0;

export const isBoolean = (x: unknown): x is boolean => typeof x === 'boolean';

export function isOneOf<T extends readonly string[]>(
  values: T,
  x: unknown,
): x is T[number] {
  return isString(x) && (values as readonly string[]).includes(x);
}

export function isArrayOf<T>(
  guard: (x: unknown) => x is T,
  x: unknown,
): x is T[] {
  return Array.isArray(x) && x.every((el) => guard(el));
}

export function isStringList(x: unknown): x is string[] {
  return Array.isArray(x) && x.every(isString);
}

export function isNumberList(x: unknown): x is number[] {
  return Array.isArray(x) && x.every(isFiniteNumber);
}

export function isOptional<T>(
  guard: (x: unknown) => x is T,
  x: unknown,
): x is T | undefined {
  return x === undefined || guard(x);
}

export function isNullable<T>(
  guard: (x: unknown) => x is T,
  x: unknown,
): x is T | null {
  return x === null || guard(x);
}
