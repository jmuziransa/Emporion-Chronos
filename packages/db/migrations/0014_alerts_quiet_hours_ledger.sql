-- 0014 — Alerts, quiet hours, escalation, immutable delivery ledger
-- (§26.2, §57, D24, §10.4).
--
-- Critical alert delivery ≤ 2s. Escalation: unacked critical → next channel
-- at 5m → all channels at 15m → repeat every 30m until acknowledged. Quiet
-- hours: critical pierces, warning queues, info batches. Launch channels
-- are in-app + email only (D24); Telegram/push arrive in Phase 2.

CREATE TABLE alert_rules (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        uuid NOT NULL REFERENCES users (id),
  instrument_id  uuid NOT NULL REFERENCES instruments (id),
  -- Condition JSON matching AlertCondition in @emporion/shared-types.
  condition      jsonb NOT NULL,
  severity       text NOT NULL CHECK (severity IN ('critical', 'warning', 'info')),
  channels       text[] NOT NULL CHECK (array_length(channels, 1) >= 1),
  enabled        boolean NOT NULL DEFAULT true,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX alert_rules_user_idx ON alert_rules (user_id, enabled);

CREATE TABLE alerts (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  rule_id     uuid NOT NULL REFERENCES alert_rules (id),
  user_id     uuid NOT NULL REFERENCES users (id),
  severity    text NOT NULL CHECK (severity IN ('critical', 'warning', 'info')),
  fired_at    timestamptz NOT NULL DEFAULT now(),
  payload     jsonb NOT NULL DEFAULT '{}'::jsonb,
  acked_at    timestamptz
);
CREATE INDEX alerts_user_fired_idx ON alerts (user_id, fired_at DESC);

-- Immutable per-channel receipt log — designed to indict the platform on
-- missed escalation steps (§57.3): every attempt, provider message id,
-- status callbacks, ack timestamps, and the escalation step that produced
-- the attempt.
CREATE TABLE alert_deliveries (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  alert_id            uuid NOT NULL REFERENCES alerts (id),
  channel             text NOT NULL CHECK (channel IN ('in-app', 'email', 'telegram', 'push', 'webhook')),
  attempt_ts          timestamptz NOT NULL DEFAULT now(),
  provider_message_id text,
  status              text NOT NULL CHECK (status IN ('pending', 'sent', 'delivered', 'failed', 'acked', 'disabled')),
  status_callback_ts  timestamptz,
  ack_ts              timestamptz,
  -- 0 = initial attempt; 1..3 = escalation tiers.
  escalation_step     integer NOT NULL DEFAULT 0
);
CREATE INDEX alert_deliveries_alert_idx ON alert_deliveries (alert_id, attempt_ts);
CREATE INDEX alert_deliveries_status_idx ON alert_deliveries (status) WHERE status IN ('pending', 'sent', 'failed');

-- One quiet-hours policy per user (UTC minutes-of-day; critical pierces).
CREATE TABLE quiet_hours (
  user_id          uuid PRIMARY KEY REFERENCES users (id),
  start_minute_utc integer NOT NULL CHECK (start_minute_utc BETWEEN 0 AND 1439),
  end_minute_utc   integer NOT NULL CHECK (end_minute_utc BETWEEN 0 AND 1439),
  days_of_week     integer[] NOT NULL
);
