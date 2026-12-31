-- 0004 — Market data: bars (Timescale hypertable when available, monthly
-- RANGE fallback otherwise), bar catalog, rollup jobs, corporate actions.
--
-- Keep Parquet archives forever (D28); Postgres hot window is 90 days, older
-- partitions detach to Parquet. Golden M1 bars are immutable versioned
-- snapshots; nightly drift diffs archive vs official venue history (§27.3).
--
-- TimescaleDB is the production configuration (docker-compose pins the
-- timescale/timescaledb image). When the extension is unavailable — e.g.
-- plain-Postgres CI sandboxes — the same tables are created as declarative
-- monthly-range partitioned tables with a DEFAULT partition, so every
-- query and constraint behaves identically.

DO $$
BEGIN
  BEGIN
    CREATE EXTENSION timescaledb;
  EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'timescaledb unavailable (%) — using declarative partition fallback', SQLERRM;
  END;
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
    EXECUTE $ddl$
      CREATE TABLE bars (
        instrument_id     uuid NOT NULL REFERENCES instruments (id),
        timeframe         text NOT NULL CHECK (timeframe IN ('1s', '1m', '5m', '15m', '30m', '1h', '4h', '1d', '1w')),
        bar_ts            timestamptz NOT NULL,
        open              numeric(20, 10) NOT NULL,
        high              numeric(20, 10) NOT NULL,
        low               numeric(20, 10) NOT NULL,
        close             numeric(20, 10) NOT NULL,
        volume            numeric(24, 8),
        formation_path    text NOT NULL CHECK (formation_path IN ('live-rollup', 'backfilled-merge')),
        revision          integer NOT NULL DEFAULT 0,
        source_connection text,
        UNIQUE (instrument_id, timeframe, bar_ts)
      )
    $ddl$;
    PERFORM create_hypertable('bars', 'bar_ts', chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);
  ELSE
    EXECUTE $ddl$
      CREATE TABLE bars (
        instrument_id     uuid NOT NULL REFERENCES instruments (id),
        timeframe         text NOT NULL CHECK (timeframe IN ('1s', '1m', '5m', '15m', '30m', '1h', '4h', '1d', '1w')),
        bar_ts            timestamptz NOT NULL,
        open              numeric(20, 10) NOT NULL,
        high              numeric(20, 10) NOT NULL,
        low               numeric(20, 10) NOT NULL,
        close             numeric(20, 10) NOT NULL,
        volume            numeric(24, 8),
        formation_path    text NOT NULL CHECK (formation_path IN ('live-rollup', 'backfilled-merge')),
        revision          integer NOT NULL DEFAULT 0,
        source_connection text,
        UNIQUE (instrument_id, timeframe, bar_ts)
      ) PARTITION BY RANGE (bar_ts)
    $ddl$;
    EXECUTE 'CREATE TABLE bars_default PARTITION OF bars DEFAULT';
    RAISE NOTICE 'bars created with declarative monthly-range fallback (default partition)';
  END IF;
END $$;

CREATE INDEX bars_lookup_idx ON bars (instrument_id, timeframe, bar_ts DESC);

-- Archive provenance: what range is actually covered, at which resolution,
-- with which golden version & checksum (§27.3).
CREATE TABLE bar_catalog (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  instrument_id   uuid NOT NULL REFERENCES instruments (id),
  timeframe       text NOT NULL CHECK (timeframe IN ('1s', '1m', '5m', '15m', '30m', '1h', '4h', '1d', '1w')),
  covered_start   timestamptz NOT NULL,
  covered_end     timestamptz NOT NULL,
  resolution      text NOT NULL,
  golden_version  text NOT NULL DEFAULT 'v1',
  checksum        text NOT NULL,
  updated_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (instrument_id, timeframe)
);

CREATE TABLE rollup_jobs (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  instrument_id  uuid NOT NULL REFERENCES instruments (id),
  from_tf        text NOT NULL,
  to_tf          text NOT NULL,
  status         text NOT NULL CHECK (status IN ('pending', 'running', 'done', 'failed')),
  window_start   timestamptz NOT NULL,
  window_end     timestamptz NOT NULL,
  started_at     timestamptz,
  finished_at    timestamptz,
  error          text
);

-- Corporate actions: dual views (as-reported + adjusted) with stored events.
CREATE TABLE corporate_actions (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  instrument_id  uuid NOT NULL REFERENCES instruments (id),
  action         text NOT NULL CHECK (action IN ('split', 'dividend', 'spinoff')),
  ex_date        date NOT NULL,
  ratio          numeric(20, 10),
  raw            jsonb,
  created_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (instrument_id, action, ex_date)
);
