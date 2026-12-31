-- 0007 — Orders, fills (hypertable), positions, double-entry ledger
-- (Table 15, §4.1, §5.2, §48.14).
--
-- Quantities are instrument units — never lots (§45.12). Partial fills are
-- recorded one-by-one; venue_fill_id catches venue duplicates. The
-- idempotency_key unique index enforces duplicate protection at DB level.

CREATE TABLE orders (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         uuid NOT NULL REFERENCES users (id),
  venue_account_id uuid NOT NULL REFERENCES venue_accounts (id),
  venue_id        text NOT NULL REFERENCES venues (id),
  -- Polymorphic source: room/bot/copy/ticket/… (ORDER_SOURCE_KINDS).
  source_kind      text NOT NULL CHECK (source_kind IN (
    'manual-ticket', 'chart-click', 'drag-modify', 'pine-strategy', 'bot',
    'copy-leg', 'mcp-proposal', 'competition', 'replay')),
  source_id       text NOT NULL DEFAULT '',
  instrument_id   uuid NOT NULL REFERENCES instruments (id),
  side            text NOT NULL CHECK (side IN ('buy', 'sell')),
  type            text NOT NULL CHECK (type IN ('market', 'limit', 'stop', 'stop-limit', 'bracket')),
  -- Instrument units — never lots.
  qty             numeric(20, 6) NOT NULL CHECK (qty > 0),
  limit_price     numeric(20, 10),
  stop_price      numeric(20, 10),
  stop_loss       numeric(20, 10),
  take_profit     numeric(20, 10),
  time_in_force   text NOT NULL DEFAULT 'gtc' CHECK (time_in_force IN ('gtc', 'day', 'ioc', 'fok', 'gtd')),
  expire_at       timestamptz,
  state           text NOT NULL DEFAULT 'formed' CHECK (state IN (
    'formed', 'dispatched', 'working', 'partially-filled', 'filled',
    'cancelled', 'rejected', 'unknown')),
  venue_order_id  text,
  filled_qty      numeric(20, 6) NOT NULL DEFAULT 0 CHECK (filled_qty >= 0),
  avg_fill_price  numeric(20, 10),
  rejection       jsonb,
  -- Unique client_order_id generated at formation (Rail 3 dedup).
  idempotency_key text NOT NULL UNIQUE,
  oco_group_id    text,
  oco_native      boolean,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX orders_account_idx ON orders (venue_account_id, created_at DESC);
CREATE INDEX orders_instrument_idx ON orders (instrument_id, created_at DESC);

-- Fills: monthly RANGE partitioning from Day 1 (§4.1). In Timescale mode
-- the unique index must include the time column, so the venue-duplicate
-- guarantee is UNIQUE (venue_fill_id, filled_at) plus a fast non-unique
-- index on venue_fill_id — same guarantee, hypertable-compatible.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
    EXECUTE $ddl$
      CREATE TABLE fills (
        -- No bare-PK: unique indexes on hypertables/partitioned tables must
        -- include the time column; identity is (venue_fill_id, filled_at).
        id            uuid NOT NULL DEFAULT gen_random_uuid(),
        order_id      uuid NOT NULL REFERENCES orders (id),
        user_id       uuid NOT NULL REFERENCES users (id),
        venue_id      text NOT NULL REFERENCES venues (id),
        venue_fill_id text NOT NULL,
        qty           numeric(20, 6) NOT NULL CHECK (qty > 0),
        price         numeric(20, 10) NOT NULL CHECK (price > 0),
        fee           numeric(20, 8) NOT NULL DEFAULT 0 CHECK (fee >= 0),
        slippage_bps  numeric(12, 4),
        filled_at     timestamptz NOT NULL,
        UNIQUE (venue_fill_id, filled_at)
      )
    $ddl$;
    PERFORM create_hypertable('fills', 'filled_at', chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);
  ELSE
    EXECUTE $ddl$
      CREATE TABLE fills (
        -- No bare-PK: unique indexes on hypertables/partitioned tables must
        -- include the time column; identity is (venue_fill_id, filled_at).
        id            uuid NOT NULL DEFAULT gen_random_uuid(),
        order_id      uuid NOT NULL REFERENCES orders (id),
        user_id       uuid NOT NULL REFERENCES users (id),
        venue_id      text NOT NULL REFERENCES venues (id),
        venue_fill_id text NOT NULL,
        qty           numeric(20, 6) NOT NULL CHECK (qty > 0),
        price         numeric(20, 10) NOT NULL CHECK (price > 0),
        fee           numeric(20, 8) NOT NULL DEFAULT 0 CHECK (fee >= 0),
        slippage_bps  numeric(12, 4),
        filled_at     timestamptz NOT NULL,
        UNIQUE (venue_fill_id, filled_at)
      ) PARTITION BY RANGE (filled_at)
    $ddl$;
    EXECUTE 'CREATE TABLE fills_default PARTITION OF fills DEFAULT';
    RAISE NOTICE 'fills created with declarative monthly-range fallback (default partition)';
  END IF;
END $$;

CREATE INDEX fills_order_idx ON fills (order_id);
CREATE INDEX fills_venue_time_idx ON fills (venue_id, filled_at DESC);
CREATE INDEX fills_venue_fill_id_idx ON fills (venue_fill_id);

-- Positions: maintained by reconciliation to venue truth — never trusts the
-- relay alone (Table 15). qty is signed units (positive long, negative short).
CREATE TABLE positions (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          uuid NOT NULL REFERENCES users (id),
  venue_account_id uuid NOT NULL REFERENCES venue_accounts (id),
  venue_id         text NOT NULL REFERENCES venues (id),
  instrument_id    uuid NOT NULL REFERENCES instruments (id),
  qty              numeric(20, 6) NOT NULL CHECK (qty <> 0),
  avg_price        numeric(20, 10) NOT NULL,
  opened_at        timestamptz NOT NULL,
  closed_at        timestamptz,
  status           text NOT NULL CHECK (status IN ('open', 'closed'))
);
-- One open position per (account, instrument).
CREATE UNIQUE INDEX positions_open_uniq ON positions (venue_account_id, instrument_id) WHERE status = 'open';

-- Double-entry ledger: every money movement is a balanced pair.
CREATE TABLE ledger_accounts (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    uuid NOT NULL REFERENCES users (id),
  owner_ref  text NOT NULL,
  kind       text NOT NULL CHECK (kind IN ('cash', 'margin', 'fees', 'realized_pnl', 'unrealized_pnl', 'other')),
  currency   text NOT NULL DEFAULT 'USD',
  balance    numeric(24, 8) NOT NULL DEFAULT 0,
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, owner_ref, kind, currency)
);

CREATE TABLE ledger_entries (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ts                  timestamptz NOT NULL DEFAULT now(),
  debit_account_id    uuid NOT NULL REFERENCES ledger_accounts (id),
  credit_account_id   uuid NOT NULL REFERENCES ledger_accounts (id),
  amount              numeric(24, 8) NOT NULL CHECK (amount > 0),
  ref_type            text NOT NULL CHECK (ref_type IN ('order', 'fill', 'fee', 'adjustment', 'subscription')),
  ref_id              uuid,
  memo                text NOT NULL DEFAULT '',
  CHECK (debit_account_id <> credit_account_id)
);
CREATE INDEX ledger_entries_ts_idx ON ledger_entries (ts DESC);
CREATE INDEX ledger_entries_ref_idx ON ledger_entries (ref_type, ref_id);
