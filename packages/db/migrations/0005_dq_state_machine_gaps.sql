-- 0005 — Data-quality state machine & gap records (§27.1, §50.4–50.5).
--
-- Per-instrument FSM: live → degraded → quarantined → halted → recovering.
-- Quarantined (>1% reject rate): chart freezes last-good state, alerts
-- fire, screener excludes, copy legs halt, backtester requires explicit
-- ack. Recovery requires evidence (N clean ticks + reconciliation pass).

CREATE TABLE dq_instrument_state (
  instrument_id      uuid PRIMARY KEY REFERENCES instruments (id),
  state              text NOT NULL CHECK (state IN ('live', 'degraded', 'quarantined', 'halted', 'recovering')),
  since              timestamptz NOT NULL DEFAULT now(),
  last_good_tick_ts  timestamptz,
  reason             text NOT NULL DEFAULT '',
  updated_at         timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE instrument_quality_events (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  instrument_id  uuid NOT NULL REFERENCES instruments (id),
  ts             timestamptz NOT NULL DEFAULT now(),
  from_state     text NOT NULL,
  to_state       text NOT NULL,
  detail         jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX instrument_quality_events_idx ON instrument_quality_events (instrument_id, ts DESC);

-- Gap detection vs the venue calendar: gaps are flagged and scheduled for
-- backfill — never silently interpolated (§27.1).
CREATE TABLE gap_records (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  instrument_id   uuid NOT NULL REFERENCES instruments (id),
  timeframe       text NOT NULL,
  start_ts        timestamptz NOT NULL,
  end_ts          timestamptz NOT NULL,
  status          text NOT NULL CHECK (status IN ('pending', 'backfilling', 'backfilled', 'unfixable')),
  detected_at     timestamptz NOT NULL DEFAULT now(),
  backfill_job_id uuid,
  CHECK (end_ts > start_ts),
  UNIQUE (instrument_id, timeframe, start_ts, end_ts)
);
