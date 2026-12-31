-- 0013 — Portfolio snapshots, attribution, tax lots & disposals
-- (§39, D10).
--
-- Tax exports: FIFO, LIFO, specific-id selectable on EVERY export (D10);
-- jurisdiction is user-declared per export. Open positions are never
-- folded into realized totals; internal transfers are excluded from
-- disposals; truth labels are carried. "Data, not tax advice."

CREATE TABLE portfolio_snapshots (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           uuid NOT NULL REFERENCES users (id),
  venue_account_id   uuid REFERENCES venue_accounts (id),
  ts                timestamptz NOT NULL DEFAULT now(),
  equity            numeric(24, 8) NOT NULL,
  cash              numeric(24, 8) NOT NULL,
  margin_used       numeric(24, 8) NOT NULL DEFAULT 0,
  positions_value   numeric(24, 8) NOT NULL DEFAULT 0,
  breakdown         jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX portfolio_snapshots_user_ts_idx ON portfolio_snapshots (user_id, ts DESC);

-- Attribution over a period: factor decompositions of P&L (1y ≤ 2s target).
CREATE TABLE attribution_records (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        uuid NOT NULL REFERENCES users (id),
  period_start   date NOT NULL,
  period_end     date NOT NULL,
  instrument_id  uuid REFERENCES instruments (id),
  strategy_id    uuid REFERENCES scripts (id),
  factor         text NOT NULL,
  contribution   numeric(24, 8) NOT NULL,
  CHECK (period_end >= period_start)
);
CREATE INDEX attribution_records_period_idx ON attribution_records (user_id, period_start, period_end);

-- Acquisition tax lots. remaining_qty tracks what is still open.
CREATE TABLE tax_lots (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           uuid NOT NULL REFERENCES users (id),
  venue_account_id  uuid NOT NULL REFERENCES venue_accounts (id),
  instrument_id     uuid NOT NULL REFERENCES instruments (id),
  acquisition_ts    timestamptz NOT NULL,
  qty               numeric(20, 6) NOT NULL CHECK (qty > 0),
  remaining_qty     numeric(20, 6) NOT NULL CHECK (remaining_qty >= 0 AND remaining_qty <= qty),
  unit_cost         numeric(20, 10) NOT NULL,
  external_ref      text,
  created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX tax_lots_account_idx ON tax_lots (venue_account_id, instrument_id, acquisition_ts);

-- Disposals consume tax lots per the user-selected method.
CREATE TABLE tax_disposals (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           uuid NOT NULL REFERENCES users (id),
  venue_account_id   uuid NOT NULL REFERENCES venue_accounts (id),
  instrument_id     uuid NOT NULL REFERENCES instruments (id),
  disposal_ts       timestamptz NOT NULL,
  qty                numeric(20, 6) NOT NULL CHECK (qty > 0),
  gross_proceeds    numeric(24, 8) NOT NULL,
  -- Method selectable on every export; jurisdiction user-declared (D10).
  method            text NOT NULL CHECK (method IN ('fifo', 'lifo', 'specific-id')),
  jurisdiction      text NOT NULL DEFAULT '',
  created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX tax_disposals_account_idx ON tax_disposals (venue_account_id, instrument_id, disposal_ts);
