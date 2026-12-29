/**
 * @emporion/shared-types — the single source of truth for cross-service
 * TypeScript contracts. Zero runtime dependencies by design: the only
 * runtime code is hand-written type guards (src/guards.ts) and const
 * tables. plugins.ts never exposes order-creation shapes (tested).
 */
export * from './brands.js';
export * from './guards.js';
export * from './errors.js';
export * from './orders.js';
export * from './market-data.js';
export * from './venues.js';
export * from './copy-engine.js';
export * from './pine.js';
export * from './alerts.js';
export * from './plugins.js';
