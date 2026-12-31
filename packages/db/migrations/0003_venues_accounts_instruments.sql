-- 0003 — Venues, instruments, per-venue session/holiday calendars, connected
-- accounts & attestations (§5.4, §6.1, Table 9).
--
-- Prop/CFD accounts default read-only & manual (§44.2/§44.8): API existence
-- is not permission. No global trading day (D47/D50): every surface reads
-- per-venue sessions and holiday calendars from these tables.

-- venue_id is the same slug used by VENUE_REGISTRY in @emporion/shared-types.
CREATE TABLE venues (
  id            text PRIMARY KEY,
  name          text NOT NULL,
  asset_classes text[] NOT NULL,
  demand_gated  boolean NOT NULL DEFAULT false,
  enabled       boolean NOT NULL DEFAULT true,
  build_order   text NOT NULL DEFAULT '',
  -- Versioned CapabilityDeclaration JSON (8-surface contract, §6.1).
  capabilities  jsonb,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE instruments (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  venue_id        text NOT NULL REFERENCES venues (id),
  symbol          text NOT NULL,
  asset_class     text NOT NULL CHECK (asset_class IN ('fx', 'cfd', 'equities', 'crypto', 'futures', 'options')),
  base_currency   text,
  quote_currency  text NOT NULL,
  -- Instrument-unit metadata (§45.12): all internal math is in units, never
  -- lots; lot conversion happens once, at venue wire encoding / display.
  tick_size       numeric(20, 10) NOT NULL CHECK (tick_size > 0),
  pip_size        numeric(20, 10) NOT NULL CHECK (pip_size > 0),
  -- Units per 1 lot (FX: 100,000 units/lot; XAUUSD: 100 oz/lot).
  contract_size   numeric(20, 6) NOT NULL CHECK (contract_size > 0),
  -- Minimum quantity step in instrument units (0.01 lot → 1,000 units).
  lot_step_units  numeric(20, 6) NOT NULL CHECK (lot_step_units > 0),
  min_qty         numeric(20, 6) NOT NULL CHECK (min_qty >= 0),
  max_qty         numeric(20, 6) NOT NULL CHECK (max_qty > 0),
  -- Initial margin fraction, e.g. 0.0333 for 30× leverage.
  margin_rate     numeric(6, 4) NOT NULL CHECK (margin_rate > 0 AND margin_rate <= 1),
  description     text NOT NULL DEFAULT '',
  UNIQUE (venue_id, symbol)
);

-- Per-venue sessions. NULL instrument_id = venue-wide default; instrument
-- rows override. 0 = Sunday … 6 = Saturday.
CREATE TABLE venue_calendars (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  venue_id         text NOT NULL REFERENCES venues (id),
  instrument_id    uuid REFERENCES instruments (id),
  day_of_week      integer NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
  open_minute_utc  integer NOT NULL CHECK (open_minute_utc BETWEEN 0 AND 1440),
  close_minute_utc integer NOT NULL CHECK (close_minute_utc BETWEEN 0 AND 1440),
  UNIQUE NULLS NOT DISTINCT (venue_id, instrument_id, day_of_week)
);

CREATE TABLE venue_holidays (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  venue_id      text NOT NULL REFERENCES venues (id),
  holiday_date  date NOT NULL,
  UNIQUE (venue_id, holiday_date)
);

CREATE TABLE venue_accounts (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id                uuid NOT NULL REFERENCES users (id),
  venue_id               text NOT NULL REFERENCES venues (id),
  external_account_ref   text NOT NULL,
  label                  text NOT NULL DEFAULT '',
  mode                   text NOT NULL CHECK (mode IN ('live', 'paper')),
  -- Default read-only until the user attests (§44.2/§44.8).
  read_only              boolean NOT NULL DEFAULT true,
  currency               text NOT NULL DEFAULT 'USD',
  created_at             timestamptz NOT NULL DEFAULT now(),
  disconnected_at        timestamptz,
  UNIQUE (user_id, venue_id, external_account_ref)
);
CREATE INDEX venue_accounts_user_idx ON venue_accounts (user_id);

-- Prop/CFD attestations: api_enabled, bots_allowed, copying_allowed.
CREATE TABLE venue_attestations (
  venue_account_id  uuid PRIMARY KEY REFERENCES venue_accounts (id),
  api_enabled       boolean NOT NULL DEFAULT false,
  bots_allowed      boolean NOT NULL DEFAULT false,
  copying_allowed   boolean NOT NULL DEFAULT false,
  attested_at        timestamptz
);

CREATE TABLE symbol_universe (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  venue_id    text NOT NULL REFERENCES venues (id),
  symbol      text NOT NULL,
  status      text NOT NULL CHECK (status IN ('active', 'delisted', 'pending')),
  added_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (venue_id, symbol)
);
