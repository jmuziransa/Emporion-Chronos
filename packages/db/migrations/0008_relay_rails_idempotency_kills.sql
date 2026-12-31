-- 0008 — Relay rails config, hash-chained append-only relay_events,
-- idempotency, kill switches, per-order audit (§48, §23.4, §55.2, D8).
--
-- relay_events is the immutable trade audit: append-only (enforced by
-- trigger), hash-chained (prev_hash → chained_hash, maintained by the
-- relay), head anchored off-host nightly, verified at every backup.
-- Zero UPDATE/DELETE allowed — the trigger raises on any mutation.

CREATE TABLE relay_rules (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  rail       text NOT NULL CHECK (rail IN (
    'auth-scope', 'kill-switch', 'idempotency', 'risk-sizing',
    'dq-session', 'rate-throttle', 'signed-dispatch')),
  rule_key   text NOT NULL,
  -- Versioned rule configuration; the rail modules define the schema.
  config     jsonb NOT NULL DEFAULT '{}'::jsonb,
  version    integer NOT NULL DEFAULT 1,
  enabled    boolean NOT NULL DEFAULT true,
  updated_by text NOT NULL DEFAULT current_user,
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (rail, rule_key, version)
);

-- Append-only hash chain. kind: rail decision / kill switch / breaker.
CREATE TABLE relay_events (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ts            timestamptz NOT NULL DEFAULT now(),
  kind          text NOT NULL,
  payload       jsonb NOT NULL,
  prev_hash     text NOT NULL,
  chained_hash  text NOT NULL
);
CREATE INDEX relay_events_ts_idx ON relay_events (ts DESC);

CREATE OR REPLACE FUNCTION forbid_mutation() RETURNS trigger AS $fn$
BEGIN
  RAISE EXCEPTION 'append-only table: % on % is forbidden', TG_OP, TG_TABLE_NAME;
END
$fn$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS relay_events_append_only ON relay_events;
CREATE TRIGGER relay_events_append_only
  BEFORE UPDATE OR DELETE ON relay_events
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

-- Rail 3 fast-path: recently-seen idempotency keys with TTL cleanup
-- (orders.idempotency_key UNIQUE remains the durable DB-level guarantee).
CREATE TABLE idempotency_keys (
  key         text PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES users (id),
  order_id    uuid REFERENCES orders (id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  consumed_at timestamptz
);
CREATE INDEX idempotency_keys_expiry_idx ON idempotency_keys (expires_at);

-- Two hardware-independent switches (D8): stop-new-intents and
-- flatten-everything, one tap each, effective within 1 heartbeat, surviving
-- restarts. 4-level scope: platform (two-person rule to lift) / venue /
-- account / strategy. scope_id is '*' at platform level.
CREATE TABLE kill_switches (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind        text NOT NULL CHECK (kind IN ('stop-new-intents', 'flatten-everything')),
  level       text NOT NULL CHECK (level IN ('platform', 'venue', 'account', 'strategy')),
  scope_id    text NOT NULL DEFAULT '*',
  active      boolean NOT NULL DEFAULT false,
  reason      text NOT NULL DEFAULT '',
  updated_by  text NOT NULL DEFAULT current_user,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (kind, level, scope_id)
);

CREATE TABLE order_audit (
  id       bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  order_id uuid NOT NULL REFERENCES orders (id),
  ts       timestamptz NOT NULL DEFAULT now(),
  event    text NOT NULL,
  detail   jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX order_audit_order_idx ON order_audit (order_id, ts DESC);
