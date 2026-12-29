import { describe, expect, it } from 'vitest';
import {
  DEFAULT_DEMAND_GATE_CONFIG,
  isDemandGateOpen,
  parseEnvOrThrow,
  resolveFeatureFlags,
  type DemandGateCounters,
} from '../src/index.js';

const counters = (attempts: number, funded = 0): DemandGateCounters => ({
  distinctConnectionAttemptsInWindow: attempts,
  fundedPartnerUsers: funded,
});

describe('demand gate (§61.3 — 50 attempts/90d OR partner ≥ 10 funded)', () => {
  it('stays closed below both thresholds', () => {
    expect(isDemandGateOpen(counters(0))).toBe(false);
    expect(isDemandGateOpen(counters(49))).toBe(false);
    expect(isDemandGateOpen(counters(30, 9))).toBe(false);
  });
  it('opens at exactly 50 attempts in the window', () => {
    expect(isDemandGateOpen(counters(50))).toBe(true);
  });
  it('opens at exactly 10 funded partner users', () => {
    expect(isDemandGateOpen(counters(0, 10))).toBe(true);
    expect(isDemandGateOpen(counters(1, 25))).toBe(true);
  });
  it('honours a custom config (e.g. a stricter pilot gate)', () => {
    const stricter = { attemptThreshold: 10, windowDays: 30, fundedPartnerUsers: 5 };
    expect(isDemandGateOpen(counters(9), stricter)).toBe(false);
    expect(isDemandGateOpen(counters(10), stricter)).toBe(true);
    expect(isDemandGateOpen(counters(0, 5), stricter)).toBe(true);
  });
  it('defaults to the canonical 50/90/10 numbers', () => {
    expect(DEFAULT_DEMAND_GATE_CONFIG).toEqual({
      attemptThreshold: 50,
      windowDays: 90,
      fundedPartnerUsers: 10,
    });
  });
});

describe('resolveFeatureFlags', () => {
  const env = parseEnvOrThrow({
    DATABASE_URL: 'postgresql://emporion:x@localhost:5432/emporion',
    REDIS_URL: 'redis://localhost:6379',
  });

  it('keeps both gated families closed when counters are low and no override exists', () => {
    const flags = resolveFeatureFlags(env, { ctrader: counters(3), dxtrade: counters(12) });
    expect(flags.ctrader.enabled).toBe(false);
    expect(flags.ctrader.demandGateOpen).toBe(false);
    expect(flags.dxtrade.enabled).toBe(false);
  });
  it('opens a family independently when its own gate trips', () => {
    const flags = resolveFeatureFlags(env, { ctrader: counters(50), dxtrade: counters(1) });
    expect(flags.ctrader.enabled).toBe(true);
    expect(flags.ctrader.demandGateOpen).toBe(true);
    expect(flags.dxtrade.enabled).toBe(false);
  });
  it('an explicit operator override enables a family even with the gate closed', () => {
    const overriddenEnv = parseEnvOrThrow({
      DATABASE_URL: 'postgresql://emporion:x@localhost:5432/emporion',
      REDIS_URL: 'redis://localhost:6379',
      FEATURE_CTRADER_ENABLED: 'true',
    });
    const flags = resolveFeatureFlags(overriddenEnv, { ctrader: counters(2), dxtrade: counters(2) });
    expect(flags.ctrader.enabled).toBe(true);
    expect(flags.ctrader.operatorOverride).toBe(true);
    expect(flags.ctrader.demandGateOpen).toBe(false);
    expect(flags.dxtrade.enabled).toBe(false);
  });
  it('launch alert channels stay in-app + email only (D24)', () => {
    const flags = resolveFeatureFlags(env, { ctrader: counters(0), dxtrade: counters(0) });
    expect(flags.telegramAlerts).toBe(false);
    expect(flags.mobilePush).toBe(false);
  });
});
