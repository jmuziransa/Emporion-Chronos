/**
 * Feature flags, including the cTrader / DXtrade demand gates.
 *
 * Gate rule (§61.3, D2/D31/D51): a gated venue family unlocks when it
 * records ≥ 50 distinct connection attempts in the trailing 90 days OR a
 * firm partnership exists with ≥ 10 funded users. When a gate is closed
 * and the operator has not explicitly enabled the family, no dead UI is
 * shown — the venue is absent, not greyed out.
 */
import type { Env } from './env.js';

/** Trailing demand-gate counters, maintained per gated venue family. */
export interface DemandGateCounters {
  /** Distinct connection attempts inside the trailing window. */
  distinctConnectionAttemptsInWindow: number;
  /** Funded users under a firm partnership (0 when no partnership exists). */
  fundedPartnerUsers: number;
}

export interface DemandGateConfig {
  attemptThreshold: number;
  windowDays: number;
  fundedPartnerUsers: number;
}

/** 50 attempts / 90 days / ≥ 10 funded (§61.3). */
export const DEFAULT_DEMAND_GATE_CONFIG: DemandGateConfig = {
  attemptThreshold: 50,
  windowDays: 90,
  fundedPartnerUsers: 10,
};

/** True when the gate opens: 50+ attempts in the window OR a ≥10-funded partnership. */
export function isDemandGateOpen(
  counters: DemandGateCounters,
  config: DemandGateConfig = DEFAULT_DEMAND_GATE_CONFIG,
): boolean {
  return (
    counters.distinctConnectionAttemptsInWindow >= config.attemptThreshold ||
    counters.fundedPartnerUsers >= config.fundedPartnerUsers
  );
}

export interface GatedVenueFlags {
  /** The family is visible/buildable: gate open OR explicit operator enable. */
  enabled: boolean;
  /** Whether the demand gate itself has opened (reported for ops). */
  demandGateOpen: boolean;
  /** Explicit operator override from configuration. */
  operatorOverride: boolean;
}

export interface FeatureFlags {
  ctrader: GatedVenueFlags;
  dxtrade: GatedVenueFlags;
  /** Launch channels are in-app + email only (D24). */
  telegramAlerts: boolean;
  mobilePush: boolean;
}

function gatedVenue(
  counters: DemandGateCounters,
  operatorOverride: boolean,
  config: DemandGateConfig,
): GatedVenueFlags {
  const demandGateOpen = isDemandGateOpen(counters, config);
  return { enabled: demandGateOpen || operatorOverride, demandGateOpen, operatorOverride };
}

/**
 * Resolve the full flag set from the parsed environment plus per-family
 * demand-gate counters.
 */
export function resolveFeatureFlags(
  env: Env,
  counters: { ctrader: DemandGateCounters; dxtrade: DemandGateCounters },
): FeatureFlags {
  const config: DemandGateConfig = {
    attemptThreshold: env.DEMAND_GATE_ATTEMPT_THRESHOLD,
    windowDays: env.DEMAND_GATE_WINDOW_DAYS,
    fundedPartnerUsers: env.DEMAND_GATE_FUNDED_PARTNER_USERS,
  };
  return {
    ctrader: gatedVenue(counters.ctrader, env.FEATURE_CTRADER_ENABLED, config),
    dxtrade: gatedVenue(counters.dxtrade, env.FEATURE_DXTRADE_ENABLED, config),
    telegramAlerts: env.FEATURE_TELEGRAM_ALERTS,
    mobilePush: env.FEATURE_MOBILE_PUSH,
  };
}
