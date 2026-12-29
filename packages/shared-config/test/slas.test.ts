import { describe, expect, it } from 'vitest';
import { SLAS } from '../src/index.js';

/**
 * Golden values for every Section 13 row (Tables 10, 11, 34). If a value
 * here changes, it must be a deliberate, PR-cited decision — not drift.
 */
describe('SLA golden table (Master Plan Section 13)', () => {
  it('data plane', () => {
    expect(SLAS.dataPlane.STREAM_TO_REDIS_WRITE_P99_MS).toBe(50);
    expect(SLAS.dataPlane.DQ_VALIDATION_PER_TICK_P99_MS).toBe(5);
    expect(SLAS.dataPlane.REDIS_PER_SYMBOL_MIB).toBeCloseTo(2.08, 2);
    expect(SLAS.dataPlane.REDIS_USAGE_ALARM_PCT).toBe(80);
    expect(SLAS.dataPlane.REDIS_200_SYMBOLS_PROVISION_MIB).toBe(512);
    expect(SLAS.dataPlane.REDIS_1000_SYMBOLS_PROVISION_GIB).toBeCloseTo(2.5, 1);
    expect(SLAS.dataPlane.WS_RECONNECT_MAX_S).toBe(5);
  });

  it('WebSocket fan-out', () => {
    expect(SLAS.webSocket.REDIS_TO_BROWSER_P99_MS).toBe(150);
    expect(SLAS.webSocket.SUBSCRIBERS).toBe(300);
    expect(SLAS.webSocket.SUSTAIN_MINUTES).toBe(10);
  });

  it('execution relay & control path', () => {
    expect(SLAS.execution.BOT_SIGNAL_TO_RELAY_ACCEPT_P99_MS).toBe(100);
    expect(SLAS.execution.RELAY_ACCEPT_TO_VENUE_ACK_P99_MS).toBe(400);
    expect(SLAS.execution.SIGNAL_TO_VENUE_ACK_E2E_P99_MS).toBe(500);
    expect(SLAS.execution.KILL_SWITCH_EFFECTIVE_WITHIN_HEARTBEATS).toBe(1);
    expect(SLAS.execution.TERMINAL_HEARTBEAT_S).toBe(10);
    expect(SLAS.execution.TERMINAL_MISSED_BEATS_ALARM).toBe(3);
  });

  it('copy fan-out (launch, same-broker)', () => {
    expect(SLAS.copy.FANOUT_P95_MS).toBe(150);
    expect(SLAS.copy.FOLLOWERS_PER_LEADER).toBe(50);
  });

  it('HFT lane budgets (D37)', () => {
    expect(SLAS.hft.TICK_TO_SIGNAL_P99_MS).toBe(1);
    expect(SLAS.hft.SIGNAL_TO_ORDER_P99_MS).toBe(3);
    expect(SLAS.hft.INTERNAL_TICK_TO_ORDER_P99_MS).toBe(5);
    expect(SLAS.hft.E2E_ACK_P99_MS).toBe(50);
    expect(SLAS.hft.JITTER_MAX_MS).toBe(2);
    expect(SLAS.hft.REGRESSION_GATE_MAX_PCT).toBe(10);
    expect(SLAS.hft.LATENCY_FALLBACK_FACTOR).toBeCloseTo(1.5, 1);
  });

  it('reconciliation', () => {
    expect(SLAS.reconciliation.CYCLE_S).toBe(60);
    expect(SLAS.reconciliation.RUN_MAX_S).toBe(30);
    expect(SLAS.reconciliation.DISAGREEMENT_MAX_PCT).toBeCloseTo(0.5, 1);
  });

  it('terminal interactions', () => {
    expect(SLAS.terminal.CHART_CLICK_TO_ACK_P99_MS).toBe(500);
    expect(SLAS.terminal.DRAG_MODIFY_P99_MS).toBe(400);
    expect(SLAS.terminal.TICKET_RISK_CALC_MAX_MS).toBe(100);
    expect(SLAS.terminal.POSITIONS_PNL_UPDATE_P99_MS).toBe(150);
    expect(SLAS.terminal.DOM_DELTA_P99_MS).toBe(250);
    expect(SLAS.terminal.REPLAY_STEP_MAX_MS).toBe(100);
  });

  it('research surfaces', () => {
    expect(SLAS.research.SCREENER_SYMBOLS).toBe(200);
    expect(SLAS.research.SCREENER_MAX_MS).toBe(500);
    expect(SLAS.research.TESTER_REPORT_MAX_S).toBe(2);
    expect(SLAS.research.BACKTEST_5Y_M1_REF_S).toBe(30);
    expect(SLAS.research.BACKTEST_50_SYM_SWEEP_REF_MIN).toBe(4);
    expect(SLAS.research.OPTIMIZER_1K_COMBO_MAX_MIN).toBe(5);
    expect(SLAS.research.NOTEBOOK_COLD_START_MAX_S).toBe(3);
    expect(SLAS.research.VERSION_DIFF_MAX_MS).toBe(500);
    expect(SLAS.research.CORRELATION_365D_MAX_S).toBe(1);
  });

  it('analytics & API surfaces', () => {
    expect(SLAS.analytics.LEADERBOARD_TOP50_MAX_MS).toBe(800);
    expect(SLAS.analytics.OPEN_BOOK_100K_MAX_MS).toBe(500);
    expect(SLAS.analytics.ENTITY_LOOKUP_MAX_MS).toBe(400);
    expect(SLAS.analytics.API_READ_P99_MS).toBe(100);
    expect(SLAS.analytics.ATTRIBUTION_1Y_MAX_S).toBe(2);
    expect(SLAS.analytics.TAX_CSV_1Y_MAX_S).toBe(5);
  });

  it('alerting & escalation', () => {
    expect(SLAS.alerts.CRITICAL_DELIVERY_MAX_S).toBe(2);
    expect([...SLAS.alerts.ESCALATION_TIER_MINUTES]).toEqual([5, 15, 30]);
    expect(SLAS.alerts.ESCALATION_REPEAT_MINUTES).toBe(30);
  });

  it('webhooks', () => {
    expect(SLAS.webhooks.DISPATCH_P99_S).toBe(5);
    expect([...SLAS.webhooks.RETRY_SCHEDULE_MINUTES]).toEqual([1, 10, 60, 360]);
  });

  it('durability', () => {
    expect(SLAS.durability.RPO_MAX_MIN).toBe(5);
    expect(SLAS.durability.RTO_MAX_MIN).toBe(30);
    expect(SLAS.durability.RESTORE_DRILL_MAX_MIN).toBe(45);
    expect(SLAS.durability.DISK_ALERT_PCT).toBe(75);
  });

  it('platform-wide capacities & ceremonies', () => {
    expect(SLAS.platform.NEWS_CAPACITY_ARTICLES_PER_DAY).toBe(1_000_000);
    expect(SLAS.platform.API_MAX_LIVE_VERSIONS).toBe(2);
    expect(SLAS.platform.API_DEPRECATION_NOTICE_QUARTERS).toBe(2);
    expect(SLAS.platform.LIVE_TRADING_COOLING_HOURS).toBe(24);
    expect(SLAS.platform.DEK_ROTATION_DAYS).toBe(90);
    expect(SLAS.platform.CERTIFICATE_INACTIVE_EXPIRY_DAYS).toBe(180);
    expect(SLAS.platform.DEMAND_GATE_ATTEMPTS).toBe(50);
    expect(SLAS.platform.DEMAND_GATE_WINDOW_DAYS).toBe(90);
    expect(SLAS.platform.DEMAND_GATE_FUNDED_PARTNERS).toBe(10);
  });
});

describe('SLA table integrity', () => {
  it('is deeply frozen', () => {
    const assertFrozen = (obj: object, path = 'SLAS'): void => {
      expect(Object.isFrozen(obj), `${path} must be frozen`).toBe(true);
      for (const [key, value] of Object.entries(obj)) {
        if (typeof value === 'object' && value !== null) {
          assertFrozen(value, `${path}.${key}`);
        }
      }
    };
    assertFrozen(SLAS);
  });
  it('arrays are frozen too', () => {
    expect(Object.isFrozen(SLAS.alerts.ESCALATION_TIER_MINUTES)).toBe(true);
    expect(Object.isFrozen(SLAS.webhooks.RETRY_SCHEDULE_MINUTES)).toBe(true);
  });
});
