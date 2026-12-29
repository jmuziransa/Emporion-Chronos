import { describe, expect, it } from 'vitest';
import {
  COPY_RISK_RAILS_DEFAULTS,
  durMs,
  instrumentId,
  isCopyLinkConfig,
  isDivergenceState,
  isNettedShadow,
  pct,
  tsMs,
  units,
  type CopyLinkConfig,
  type DivergenceState,
  type NettedShadow,
} from '../src/index.js';

const validConfig: CopyLinkConfig = {
  groupId: 'cg-1',
  followerAccountId: 'acct-follower-1',
  symbolFilter: { allow: ['EURUSD', 'GBPUSD'], deny: ['XAUUSD'], map: { EURUSD: 'EURUSD' } },
  direction: 'same',
  onlyDuringLeaderSession: true,
  lotRefiner: { minQty: units(1_000), maxQty: units(500_000) },
  executionDelay: { minMs: durMs(0), maxMs: durMs(250) },
  sizing: { mode: 'equity-proportional', ratio: 0.5 },
  riskRails: {
    dailyLossLimitPct: pct(5),
    maxDrawdownPct: pct(10),
    maxOpenPositions: 8,
    consecutiveRejectHalt: { rejects: 3, windowMs: durMs(60_000) },
    slippageDivergenceFlagPctOfSpread: pct(20),
    slippageAutoPauseAtSpreadMultiple: 2,
  },
};

const validShadow: NettedShadow = {
  instrument: instrumentId('EURUSD'),
  targetNet: units(66_000),
  actualNet: units(66_000),
  pending: units(0),
  updatedAt: tsMs(1_735_546_000_000),
};

const validDivergence: DivergenceState = {
  state: 'none',
  causes: [],
};

describe('copy link config guard', () => {
  it('accepts a valid config', () => {
    expect(isCopyLinkConfig(validConfig)).toBe(true);
  });
  it('survives a JSON round-trip', () => {
    expect(isCopyLinkConfig(JSON.parse(JSON.stringify(validConfig)) as unknown)).toBe(true);
  });
  it('rejects an inverted execution delay window', () => {
    expect(isCopyLinkConfig({ ...validConfig, executionDelay: { minMs: 500, maxMs: 100 } })).toBe(false);
  });
  it('rejects an unknown sizing mode', () => {
    expect(isCopyLinkConfig({ ...validConfig, sizing: { mode: 'vibes' } })).toBe(false);
  });
  it('rejects a config with a zero lot-refiner max', () => {
    expect(isCopyLinkConfig({ ...validConfig, lotRefiner: { minQty: units(0), maxQty: units(0) } })).toBe(false);
  });
});

describe('Table 7 risk rail defaults', () => {
  it('consecutive-reject halt defaults to 3 rejects in 60 s', () => {
    expect(COPY_RISK_RAILS_DEFAULTS.consecutiveRejectHalt).toEqual({ rejects: 3, windowMs: 60_000 });
  });
  it('slippage divergence flags at 20% of leader spread and auto-pauses at 2×', () => {
    expect(COPY_RISK_RAILS_DEFAULTS.slippageDivergenceFlagPctOfSpread).toBe(20);
    expect(COPY_RISK_RAILS_DEFAULTS.slippageAutoPauseAtSpreadMultiple).toBe(2);
  });
  it('prop-firm presets: 5% daily loss / 10% total drawdown (D18)', () => {
    expect(COPY_RISK_RAILS_DEFAULTS.dailyLossLimitPct).toBe(5);
    expect(COPY_RISK_RAILS_DEFAULTS.maxDrawdownPct).toBe(10);
  });
});

describe('netted shadow & divergence guards', () => {
  it('accepts a valid netted shadow and rejects mangled ones', () => {
    expect(isNettedShadow(validShadow)).toBe(true);
    expect(isNettedShadow(JSON.parse(JSON.stringify(validShadow)) as unknown)).toBe(true);
    const mangled = JSON.parse(JSON.stringify(validShadow)) as Record<string, unknown>;
    delete mangled.pending;
    expect(isNettedShadow(mangled)).toBe(false);
  });
  it('accepts a valid divergence state', () => {
    expect(isDivergenceState(validDivergence)).toBe(true);
  });
  it('rejects a divergence state with an unknown cause kind', () => {
    expect(
      isDivergenceState({ state: 'flagged', causes: [{ kind: 'vibes', detail: 'x' }] }),
    ).toBe(false);
  });
  it('accepts a flagged divergence with itemized causes', () => {
    const flagged: DivergenceState = {
      state: 'flagged',
      causes: [
        { kind: 'slippage', detail: 'fill 0.8 pip worse than leader spread allowance' },
        { kind: 'missing-fill', detail: 'order a-77 never filled' },
      ],
    };
    expect(isDivergenceState(flagged)).toBe(true);
  });
});
