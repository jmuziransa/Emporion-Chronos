-- 0011 — Backtests, walk-forward folds, Monte Carlo, info-only dossiers
-- (§25, §52, D34–D36, D40).
--
-- Run envelope (§52.1): locked hash of (script_version, inputs,
-- instrument, timeframe, date_range, venue_model, initial_capital,
-- golden_bars_version). Identical envelopes reproduce byte-for-byte.

CREATE TABLE backtest_runs (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             uuid NOT NULL REFERENCES users (id),
  script_version_id   uuid NOT NULL REFERENCES script_versions (id),
  instrument_id       uuid NOT NULL REFERENCES instruments (id),
  timeframe           text NOT NULL CHECK (timeframe IN ('1s', '1m', '5m', '15m', '30m', '1h', '4h', '1d', '1w')),
  date_start          date NOT NULL,
  date_end            date NOT NULL,
  -- Conservative fill model config (spread, commission, slippage, delay).
  venue_model         jsonb NOT NULL,
  initial_capital     numeric(24, 8) NOT NULL CHECK (initial_capital > 0),
  inputs              jsonb NOT NULL DEFAULT '{}'::jsonb,
  envelope_hash       text NOT NULL UNIQUE,
  metrics             jsonb,
  golden_bars_version text NOT NULL DEFAULT 'v1',
  status              text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'done', 'failed')),
  error               text,
  created_at          timestamptz NOT NULL DEFAULT now(),
  finished_at         timestamptz,
  CHECK (date_end >= date_start)
);

-- Rolling IS/OOS folds (default 12m IS / 3m OOS, 16 folds over 5y, §52.4).
-- OOS is structurally hidden from the optimizer.
CREATE TABLE walk_forward_folds (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  backtest_run_id uuid NOT NULL REFERENCES backtest_runs (id),
  fold_index      integer NOT NULL,
  train_start     date NOT NULL,
  train_end       date NOT NULL,
  test_start      date NOT NULL,
  test_end        date NOT NULL,
  train_metrics   jsonb NOT NULL DEFAULT '{}'::jsonb,
  test_metrics    jsonb NOT NULL DEFAULT '{}'::jsonb,
  -- OOS return / IS return.
  wf_efficiency   numeric(12, 6),
  UNIQUE (backtest_run_id, fold_index),
  CHECK (train_end >= train_start AND test_end >= test_start)
);

-- 10,000 resamples → p5/median/p95 max DD, ruin probability, prop-firm-sim
-- pass probability (§52.8).
CREATE TABLE monte_carlo_runs (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  backtest_run_id uuid NOT NULL REFERENCES backtest_runs (id),
  method          text NOT NULL CHECK (method IN ('shuffle', 'bootstrap')),
  resamples       integer NOT NULL CHECK (resamples > 0),
  p5_dd           numeric(12, 6),
  median_dd       numeric(12, 6),
  p95_dd          numeric(12, 6),
  ruin_prob        numeric(12, 6),
  pass_prob       numeric(12, 6),
  created_at      timestamptz NOT NULL DEFAULT now()
);

-- Paper-to-live dossier: information-only, zero pass/fail thresholds
-- (D34–D36). info_only is hard-locked true — there are no numeric
-- live-trading gates anywhere in this platform.
CREATE TABLE strategy_dossiers (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  backtest_run_id uuid NOT NULL UNIQUE REFERENCES backtest_runs (id),
  content         jsonb NOT NULL,
  info_only       boolean NOT NULL DEFAULT true CHECK (info_only),
  created_at      timestamptz NOT NULL DEFAULT now()
);
