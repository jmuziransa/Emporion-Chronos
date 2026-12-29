/**
 * Alert contracts (Master Plan §10.4, §26.2, §57; D24).
 *
 * Launch channels: in-app + email (Telegram/push later). Delivery ≤ 2 s
 * for critical alerts; unacknowledged critical alerts escalate 5m → 15m →
 * repeat every 30m. Quiet hours: critical pierces, warning queues, info
 * batches. The delivery ledger is designed to indict the platform on
 * missed steps.
 */
import type { InstrumentId, Price, TimestampMs } from './brands.js';
import { isFiniteNumber, isOneOf, isOptional, isRecord, isString } from './guards.js';

export const ALERT_SEVERITIES = ['critical', 'warning', 'info'] as const;
export type AlertSeverity = (typeof ALERT_SEVERITIES)[number];

export const ALERT_CHANNELS = ['in-app', 'email', 'telegram', 'push', 'webhook'] as const;
export type AlertChannel = (typeof ALERT_CHANNELS)[number];

export const ALERT_CONDITION_KINDS = [
  'price-crossing',
  'price-crossing-down',
  'price-greater-than',
  'price-less-than',
  'indicator-condition',
  'pine-alert',
  'drawing-touch',
] as const;
export type AlertConditionKind = (typeof ALERT_CONDITION_KINDS)[number];

export type ComparisonOperator = '>' | '>=' | '<' | '<=' | '==' | '!=';

/** Indicator-backed condition (same Pine expressions as charts). */
export interface IndicatorCondition {
  builtin: string;
  operator: ComparisonOperator;
  operand: number;
}

export interface AlertCondition {
  kind: AlertConditionKind;
  value?: Price;
  indicator?: IndicatorCondition;
}

/** Alert rule as evaluated by the rule engine (≤ 2 s evaluation). */
export interface AlertRule {
  id: string;
  accountId: string;
  instrument: InstrumentId;
  condition: AlertCondition;
  severity: AlertSeverity;
  channels: readonly AlertChannel[];
  enabled: boolean;
}

/** Per-account quiet hours (UTC minutes-of-day). Critical severity always pierces. */
export interface QuietHours {
  startMinuteUtc: number;
  endMinuteUtc: number;
  /** 0 = Sunday … 6 = Saturday. */
  daysOfWeek: readonly number[];
}

/** Escalation policy: unacked critical → next channel at 5m → all channels at 15m → repeat every 30m. */
export interface EscalationPolicy {
  tiersMinutes: readonly [number, number, number];
  repeatEveryMinutes: number;
}

/** Webhook retry ladder ends in 'disabled' with owner notification (§60.5). */
export const DELIVERY_STATUSES = ['pending', 'sent', 'delivered', 'failed', 'acked', 'disabled'] as const;
export type DeliveryStatus = (typeof DELIVERY_STATUSES)[number];

/** Immutable per-channel receipt log entry (§57.3). */
export interface DeliveryLedgerEntry {
  id: string;
  alertId: string;
  channel: AlertChannel;
  attemptTs: TimestampMs;
  providerMessageId?: string;
  status: DeliveryStatus;
  statusCallbackTs?: TimestampMs;
  ackTs?: TimestampMs;
  /** Escalation step that produced this attempt (0 = initial). */
  escalationStep: number;
}

export function isIndicatorCondition(x: unknown): x is IndicatorCondition {
  if (!isRecord(x)) return false;
  return (
    isString(x.builtin) &&
    isOneOf(['>', '>=', '<', '<=', '==', '!='], x.operator) &&
    isFiniteNumber(x.operand)
  );
}

export function isAlertCondition(x: unknown): x is AlertCondition {
  if (!isRecord(x)) return false;
  return (
    isOneOf(ALERT_CONDITION_KINDS, x.kind) &&
    isOptional(isFiniteNumber, x.value) &&
    isOptional(isIndicatorCondition, x.indicator)
  );
}

export function isAlertRule(x: unknown): x is AlertRule {
  if (!isRecord(x)) return false;
  return (
    isString(x.id) &&
    isString(x.accountId) &&
    isString(x.instrument) &&
    isAlertCondition(x.condition) &&
    isOneOf(ALERT_SEVERITIES, x.severity) &&
    Array.isArray(x.channels) &&
    x.channels.every((c) => isOneOf(ALERT_CHANNELS, c)) &&
    typeof x.enabled === 'boolean'
  );
}

export function isQuietHours(x: unknown): x is QuietHours {
  if (!isRecord(x)) return false;
  return (
    isFiniteNumber(x.startMinuteUtc) &&
    x.startMinuteUtc >= 0 &&
    x.startMinuteUtc < 1440 &&
    isFiniteNumber(x.endMinuteUtc) &&
    x.endMinuteUtc >= 0 &&
    x.endMinuteUtc < 1440 &&
    Array.isArray(x.daysOfWeek) &&
    x.daysOfWeek.every((d) => isFiniteNumber(d) && d >= 0 && d <= 6)
  );
}

export function isDeliveryLedgerEntry(x: unknown): x is DeliveryLedgerEntry {
  if (!isRecord(x)) return false;
  return (
    isString(x.id) &&
    isString(x.alertId) &&
    isOneOf(ALERT_CHANNELS, x.channel) &&
    isFiniteNumber(x.attemptTs) &&
    isOptional(isString, x.providerMessageId) &&
    isOneOf(DELIVERY_STATUSES, x.status) &&
    isOptional(isFiniteNumber, x.statusCallbackTs) &&
    isOptional(isFiniteNumber, x.ackTs) &&
    isFiniteNumber(x.escalationStep)
  );
}

export function isEscalationPolicy(x: unknown): x is EscalationPolicy {
  if (!isRecord(x)) return false;
  return (
    Array.isArray(x.tiersMinutes) &&
    x.tiersMinutes.length === 3 &&
    x.tiersMinutes.every(isFiniteNumber) &&
    isFiniteNumber(x.repeatEveryMinutes)
  );
}
