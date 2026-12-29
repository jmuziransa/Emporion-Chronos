/**
 * Consolidated numeric promises & performance budgets (Master Plan
 * Section 13 — Tables 10, 11, 34). Single source of truth: services
 * import these constants instead of re-declaring numbers; tests assert
 * them against the golden table. Values are frozen deeply.
 *
 * D40 note: backtest-speed rows are the reference benchmarks the first
 * real run locks; D37b: HFT budgets re-derive at 1.5× observed baseline
 * if the live baseline misses target (targets, never launch blockers —
 * D36).
 */
function deepFreeze<T>(value: T): T {
  if (Object.isFrozen(value)) return value;
  if (Array.isArray(value)) {
    for (const el of value) {
      if (typeof el === 'object' && el !== null) deepFreeze(el);
    }
  } else if (typeof value === 'object' && value !== null) {
    for (const el of Object.values(value)) {
      if (typeof el === 'object' && el !== null) deepFreeze(el);
    }
  }
  return Object.freeze(value);
}

export const SLAS = deepFreeze({
  /** Table 10 — data plane. */
  dataPlane: Object.freeze({
    /** Stream frame → Redis write. */
    STREAM_TO_REDIS_WRITE_P99_MS: 50,
    /** DQ validation pass per tick. */
    DQ_VALIDATION_PER_TICK_P99_MS: 5,
    /** Redis footprint budget per symbol (1.3× overhead included). */
    REDIS_PER_SYMBOL_MIB: 2.08,
    /** Usage alarm at 80% of the Redis ceiling. */
    REDIS_USAGE_ALARM_PCT: 80,
    /** Provision for 200 symbols = 417 MiB. */
    REDIS_200_SYMBOLS_PROVISION_MIB: 512,
    /** Provision for 1,000 symbols = 2.08 GiB. */
    REDIS_1000_SYMBOLS_PROVISION_GIB: 2.5,
    /** WS reconnect budget. */
    WS_RECONNECT_MAX_S: 5,
  }),

  /** Table 10 — WebSocket fan-out. */
  webSocket: Object.freeze({
    /** Redis publish → browser WS delivery. */
    REDIS_TO_BROWSER_P99_MS: 150,
    /** Sustained concurrent WS subscribers. */
    SUBSCRIBERS: 300,
    /** …for 10 minutes. */
    SUSTAIN_MINUTES: 10,
  }),

  /** Table 10 — execution relay & control path. */
  execution: Object.freeze({
    /** Bot signal → relay accept. */
    BOT_SIGNAL_TO_RELAY_ACCEPT_P99_MS: 100,
    /** Relay accept → venue ack (our side). */
    RELAY_ACCEPT_TO_VENUE_ACK_P99_MS: 400,
    /** Signal → venue ack, end to end. */
    SIGNAL_TO_VENUE_ACK_E2E_P99_MS: 500,
    /** Kill switches are effective within 1 heartbeat (D8). */
    KILL_SWITCH_EFFECTIVE_WITHIN_HEARTBEATS: 1,
    /** Terminal bridge heartbeat. */
    TERMINAL_HEARTBEAT_S: 10,
    /** Alarm after 3 missed beats. */
    TERMINAL_MISSED_BEATS_ALARM: 3,
  }),

  /** D38/D44 — copy engine (launch, same-broker). */
  copy: Object.freeze({
    /** Leader fill → follower order. */
    FANOUT_P95_MS: 150,
    /** Followers per leader at launch. (Reference: 300 ms p99 @ 32.) */
    FOLLOWERS_PER_LEADER: 50,
  }),

  /** D37/D37b — Rust HFT lane on ONE. */
  hft: Object.freeze({
    TICK_TO_SIGNAL_P99_MS: 1,
    SIGNAL_TO_ORDER_P99_MS: 3,
    INTERNAL_TICK_TO_ORDER_P99_MS: 5,
    E2E_ACK_P99_MS: 50,
    JITTER_MAX_MS: 2,
    /** Max regression vs baseline before the ± gate trips. */
    REGRESSION_GATE_MAX_PCT: 10,
    /** Auto-trip to the standard relay at 1.5× latency regression. */
    LATENCY_FALLBACK_FACTOR: 1.5,
  }),

  /** Table 24 — reconciliation. */
  reconciliation: Object.freeze({
    CYCLE_S: 60,
    RUN_MAX_S: 30,
    DISAGREEMENT_MAX_PCT: 0.5,
  }),

  /** Table 11 — terminal interactions. */
  terminal: Object.freeze({
    CHART_CLICK_TO_ACK_P99_MS: 500,
    DRAG_MODIFY_P99_MS: 400,
    TICKET_RISK_CALC_MAX_MS: 100,
    POSITIONS_PNL_UPDATE_P99_MS: 150,
    DOM_DELTA_P99_MS: 250,
    REPLAY_STEP_MAX_MS: 100,
  }),

  /** Table 11 — research surfaces. */
  research: Object.freeze({
    SCREENER_SYMBOLS: 200,
    SCREENER_MAX_MS: 500,
    TESTER_REPORT_MAX_S: 2,
    /** Reference 5y M1 benchmark (first run locks the SLA row — D40). */
    BACKTEST_5Y_M1_REF_S: 30,
    BACKTEST_50_SYM_SWEEP_REF_MIN: 4,
    OPTIMIZER_1K_COMBO_MAX_MIN: 5,
    NOTEBOOK_COLD_START_MAX_S: 3,
    VERSION_DIFF_MAX_MS: 500,
    CORRELATION_365D_MAX_S: 1,
  }),

  /** Table 10/11 — analytics & API surfaces. */
  analytics: Object.freeze({
    LEADERBOARD_TOP50_MAX_MS: 800,
    OPEN_BOOK_100K_MAX_MS: 500,
    ENTITY_LOOKUP_MAX_MS: 400,
    API_READ_P99_MS: 100,
    ATTRIBUTION_1Y_MAX_S: 2,
    TAX_CSV_1Y_MAX_S: 5,
  }),

  /** Table 10 — alerting (§10.4). */
  alerts: Object.freeze({
    CRITICAL_DELIVERY_MAX_S: 2,
    /** Unacked critical → next channel at 5m → all channels at 15m → repeat every 30m. */
    ESCALATION_TIER_MINUTES: Object.freeze([5, 15, 30]),
    ESCALATION_REPEAT_MINUTES: 30,
  }),

  /** §60.5 — signed webhooks. */
  webhooks: Object.freeze({
    DISPATCH_P99_S: 5,
    /** Fixed retry ladder: 1m, 10m, 1h, 6h — then disable with owner notification. */
    RETRY_SCHEDULE_MINUTES: Object.freeze([1, 10, 60, 360]),
  }),

  /** D42 / D28b — durability. */
  durability: Object.freeze({
    RPO_MAX_MIN: 5,
    RTO_MAX_MIN: 30,
    RESTORE_DRILL_MAX_MIN: 45,
    DISK_ALERT_PCT: 75,
  }),

  /** Platform-wide capacities & ceremonies. */
  platform: Object.freeze({
    /** GDELT firehose capacity (D39). */
    NEWS_CAPACITY_ARTICLES_PER_DAY: 1_000_000,
    /** API deprecation policy: 2 live versions, 2 quarters notice. */
    API_MAX_LIVE_VERSIONS: 2,
    API_DEPRECATION_NOTICE_QUARTERS: 2,
    /** Live-trading ceremony cooling delay per user/venue (§56.2). */
    LIVE_TRADING_COOLING_HOURS: 24,
    /** Online DEK rotation cadence (D17/§56.4). */
    DEK_ROTATION_DAYS: 90,
    /** Certificate inactivity expiry (§37.1). */
    CERTIFICATE_INACTIVE_EXPIRY_DAYS: 180,
    /** Demand triggers for cTrader / DXtrade (§61.3): 50 attempts/90d OR partner ≥ 10 funded. */
    DEMAND_GATE_ATTEMPTS: 50,
    DEMAND_GATE_WINDOW_DAYS: 90,
    DEMAND_GATE_FUNDED_PARTNERS: 10,
  }),
});

export type Slas = typeof SLAS;
