import { describe, expect, it } from 'vitest';
import {
  instrumentId,
  isAlertRule,
  isDeliveryLedgerEntry,
  isEscalationPolicy,
  isQuietHours,
  price,
  tsMs,
  type AlertRule,
  type DeliveryLedgerEntry,
  type EscalationPolicy,
  type QuietHours,
} from '../src/index.js';

const validRule: AlertRule = {
  id: 'ar-1',
  accountId: 'acct-1',
  instrument: instrumentId('EURUSD'),
  condition: { kind: 'price-crossing', value: price(1.0900) },
  severity: 'critical',
  channels: ['in-app', 'email'],
  enabled: true,
};

const validQuietHours: QuietHours = {
  startMinuteUtc: 22 * 60,
  endMinuteUtc: 6 * 60,
  daysOfWeek: [0, 1, 2, 3, 4, 5, 6],
};

const validEscalation: EscalationPolicy = {
  tiersMinutes: [5, 15, 30],
  repeatEveryMinutes: 30,
};

const validLedgerEntry: DeliveryLedgerEntry = {
  id: 'dle-1',
  alertId: 'ar-1',
  channel: 'email',
  attemptTs: tsMs(1_735_546_000_000),
  providerMessageId: 'prov-99',
  status: 'delivered',
  ackTs: tsMs(1_735_546_000_800),
  escalationStep: 0,
};

describe('alert rule guard', () => {
  it('accepts a valid rule', () => {
    expect(isAlertRule(validRule)).toBe(true);
  });
  it('survives a JSON round-trip', () => {
    expect(isAlertRule(JSON.parse(JSON.stringify(validRule)) as unknown)).toBe(true);
  });
  it('rejects an unknown condition kind', () => {
    expect(isAlertRule({ ...validRule, condition: { kind: 'gut-feeling' } })).toBe(false);
  });
  it('rejects an unknown channel', () => {
    expect(isAlertRule({ ...validRule, channels: ['fax'] })).toBe(false);
  });
  it('rejects an unknown severity', () => {
    expect(isAlertRule({ ...validRule, severity: 'urgent-ish' })).toBe(false);
  });
});

describe('quiet hours & escalation', () => {
  it('accepts valid quiet hours', () => {
    expect(isQuietHours(validQuietHours)).toBe(true);
  });
  it('rejects quiet hours with minute 1440+ (0..1439 is the range)', () => {
    expect(isQuietHours({ ...validQuietHours, startMinuteUtc: 1440 })).toBe(false);
  });
  it('accepts the 5m/15m/30m escalation policy with 30m repeat', () => {
    expect(isEscalationPolicy(validEscalation)).toBe(true);
    expect(validEscalation.tiersMinutes).toEqual([5, 15, 30]);
  });
  it('rejects a two-tier escalation policy', () => {
    expect(isEscalationPolicy({ tiersMinutes: [5, 15], repeatEveryMinutes: 30 })).toBe(false);
  });
});

describe('delivery ledger guard (§57.3)', () => {
  it('accepts a valid ledger entry', () => {
    expect(isDeliveryLedgerEntry(validLedgerEntry)).toBe(true);
  });
  it('survives a JSON round-trip', () => {
    expect(isDeliveryLedgerEntry(JSON.parse(JSON.stringify(validLedgerEntry)) as unknown)).toBe(true);
  });
  it('rejects an unknown delivery status', () => {
    expect(isDeliveryLedgerEntry({ ...validLedgerEntry, status: 'probably-sent' })).toBe(false);
  });
  it('rejects a ledger entry missing the attempt timestamp (indictable step)', () => {
    const mangled = JSON.parse(JSON.stringify(validLedgerEntry)) as Record<string, unknown>;
    delete mangled.attemptTs;
    expect(isDeliveryLedgerEntry(mangled)).toBe(false);
  });
});
