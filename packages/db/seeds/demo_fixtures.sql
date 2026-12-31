-- Seed: worked demo fixtures (paper venue only, simulated money — the
-- paper-everywhere rule §54.2 uses the exact same ticket, rails, journal
-- and quality gate).
--
-- Fixtures carried (referenced by tests in every later stage):
--  * $10,000 equity, 1% risk, 15-pip EURUSD stop → 66,000 units (0.66 lots),
--    $99 risked, $71,565 notional, $2,386 margin @ 30×.
--  * Composite risk score inputs: 12% DD + 4/60 daily-loss days + 12% of
--    spread slippage → 33.0 (low band) — computed by the Stage 10
--    risk-score module from backtest_runs.metrics.
--
-- The demo user's password hash is computed at runtime by the seed runner
-- (never stored in SQL — nothing password-shaped lives in this repo).
-- All rows use fixed UUIDs and ON CONFLICT DO NOTHING → fully idempotent.

-- ── System reference data ───────────────────────────────────────────────
INSERT INTO roles (id, name, description) VALUES
  ('00000000-0000-4000-8000-0000000000f1', 'owner',  'Platform owner (two-person rule on DB/vault/audit)'),
  ('00000000-0000-4000-8000-0000000000f2', 'admin',  'Workspace admin'),
  ('00000000-0000-4000-8000-0000000000f3', 'trader', 'Trading surfaces'),
  ('00000000-0000-4000-8000-0000000000f4', 'viewer', 'Read-only viewer')
ON CONFLICT (name) DO NOTHING;

INSERT INTO plans (id, name, description, price_monthly) VALUES
  ('00000000-0000-4000-8000-0000000000fa', 'free', 'Paper trading unlimited; 1 live-venue connection; all safety surfaces free (D12/D48)', 0),
  ('00000000-0000-4000-8000-0000000000fb', 'pro',  'Individual live trading', 29),
  ('00000000-0000-4000-8000-0000000000fc', 'team', 'Shared workspaces and copy groups', 99)
ON CONFLICT (name) DO NOTHING;

-- Free tier hard limits (D12/D48).
INSERT INTO plan_limits (plan_id, limit_key, limit_value) VALUES
  ('00000000-0000-4000-8000-0000000000fa', 'live_venue_connections', '1'),
  ('00000000-0000-4000-8000-0000000000fa', 'paper_trading',          'unlimited'),
  ('00000000-0000-4000-8000-0000000000fb', 'live_venue_connections', '10'),
  ('00000000-0000-4000-8000-0000000000fc', 'live_venue_connections', '25')
ON CONFLICT (plan_id, limit_key) DO NOTHING;

-- ── Demo identity ───────────────────────────────────────────────────────
INSERT INTO users (id, email, display_name) VALUES
  ('00000000-0000-4000-8000-000000000001', 'demo@emporion.local', 'Demo Trader')
ON CONFLICT (email) DO NOTHING;

INSERT INTO user_roles (user_id, role_id) VALUES
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-0000000000f3')
ON CONFLICT DO NOTHING;

INSERT INTO subscriptions (user_id, plan_id, status, period_start, period_end) VALUES
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-0000000000fa', 'active',
   '2026-01-01T00:00:00Z', '2100-01-01T00:00:00Z')
ON CONFLICT DO NOTHING;

INSERT INTO workspaces (id, name, owner_user_id) VALUES
  ('00000000-0000-4000-8000-0000000000fd', 'Demo Workspace', '00000000-0000-4000-8000-000000000001')
ON CONFLICT (id) DO NOTHING;

INSERT INTO workspace_members (workspace_id, user_id, role) VALUES
  ('00000000-0000-4000-8000-0000000000fd', '00000000-0000-4000-8000-000000000001', 'admin')
ON CONFLICT DO NOTHING;

-- ── Demo paper account ($10,000) ────────────────────────────────────────
INSERT INTO venue_accounts (id, user_id, venue_id, external_account_ref, label, mode, read_only, currency) VALUES
  ('00000000-0000-4000-8000-00000000a001', '00000000-0000-4000-8000-000000000001',
   'paper-sim', 'DEMO-PAPER-001', 'Demo paper account', 'paper', false, 'USD')
ON CONFLICT (user_id, venue_id, external_account_ref) DO NOTHING;

-- Paper demo is api-attested; bots/copy stay manual (§44.2/§44.8 defaults).
INSERT INTO venue_attestations (venue_account_id, api_enabled, bots_allowed, copying_allowed, attested_at) VALUES
  ('00000000-0000-4000-8000-00000000a001', true, false, false, '2026-01-01T00:00:00Z')
ON CONFLICT (venue_account_id) DO NOTHING;

INSERT INTO dq_instrument_state (instrument_id, state, since, last_good_tick_ts) VALUES
  ('11111111-0000-4000-8000-00000000e001', 'live', '2026-01-01T00:00:00Z', '2026-01-05T23:59:00Z')
ON CONFLICT (instrument_id) DO NOTHING;

-- ── Double-entry ledger: funding + commission ────────────────────────────
INSERT INTO ledger_accounts (id, user_id, owner_ref, kind, currency, balance) VALUES
  ('00000000-0000-4000-8000-000000000da1', '00000000-0000-4000-8000-000000000001', 'DEMO-PAPER-001:cash',    'cash',    'USD', 9999.65),
  ('00000000-0000-4000-8000-000000000da2', '00000000-0000-4000-8000-000000000001', 'DEMO-PAPER-001:capital', 'other',   'USD', 10000.00),
  ('00000000-0000-4000-8000-000000000da3', '00000000-0000-4000-8000-000000000001', 'DEMO-PAPER-001:fees',    'fees',   'USD', 0.35)
ON CONFLICT (user_id, owner_ref, kind, currency) DO NOTHING;

INSERT INTO ledger_entries (id, debit_account_id, credit_account_id, amount, ref_type, memo) VALUES
  ('00000000-0000-4000-8000-000000000db1', '00000000-0000-4000-8000-000000000da1', '00000000-0000-4000-8000-000000000da2', 10000.00, 'adjustment', 'Demo funding: $10,000 paper capital'),
  ('00000000-0000-4000-8000-000000000db2', '00000000-0000-4000-8000-000000000da3', '00000000-0000-4000-8000-000000000da1', 0.35, 'fee', 'Commission on worked fixture fill')
ON CONFLICT (id) DO NOTHING;

-- ── Worked order fixture: $10k / 1% / 15-pip → 66,000 units ──────────────
-- Raw size = $100 / (15 × 0.0001) = 666,666.7 units? No — $100 / $0.0015 per
-- unit = 66,666.7 units = 0.6667 lots; floored to the 1,000-unit lot step →
-- 66,000 units (0.66 lots). Actual risk $99 ≤ $100 budget. Entry 1.08432 →
-- notional $71,565; margin @ 30× (1/0.0333) ≈ $2,386.
INSERT INTO orders (id, user_id, venue_account_id, venue_id, source_kind, source_id,
                    instrument_id, side, type, qty, limit_price, stop_loss,
                    state, filled_qty, avg_fill_price, idempotency_key, created_at, updated_at) VALUES
  ('00000000-0000-4000-8000-0000000000d1', '00000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-00000000a001', 'paper-sim', 'manual-ticket', 'ticket-demo-001',
   '11111111-0000-4000-8000-00000000e001', 'buy', 'limit', 66000, 1.08432, 1.08282,
   'filled', 66000, 1.08432, 'demo-worked-order-001',
   '2026-01-05T10:31:00Z', '2026-01-05T10:32:00Z')
ON CONFLICT (idempotency_key) DO NOTHING;

INSERT INTO fills (id, order_id, user_id, venue_id, venue_fill_id, qty, price, fee, slippage_bps, filled_at) VALUES
  ('00000000-0000-4000-8000-0000000000d2', '00000000-0000-4000-8000-0000000000d1',
   '00000000-0000-4000-8000-000000000001', 'paper-sim', 'PAPER-FILL-000001',
   66000, 1.08432, 0.35, 0.9, '2026-01-05T10:32:00Z')
ON CONFLICT (venue_fill_id, filled_at) DO NOTHING;

INSERT INTO positions (id, user_id, venue_account_id, venue_id, instrument_id, qty, avg_price, opened_at, status) VALUES
  ('00000000-0000-4000-8000-0000000000d3', '00000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-00000000a001', 'paper-sim', '11111111-0000-4000-8000-00000000e001',
   66000, 1.08432, '2026-01-05T10:32:00Z', 'open')
ON CONFLICT (id) DO NOTHING;

INSERT INTO order_audit (order_id, event, detail)
SELECT o.order_id::uuid, o.event, o.detail::jsonb
FROM (VALUES
  ('00000000-0000-4000-8000-0000000000d1', 'rail-pipeline-accepted',
   '{"rails": ["auth-scope", "kill-switch", "idempotency", "risk-sizing", "dq-session", "rate-throttle", "signed-dispatch"]}'),
  ('00000000-0000-4000-8000-0000000000d1', 'fill-recorded',
   '{"qty": 66000, "price": 1.08432, "risk_usd": 99}')
) AS o(order_id, event, detail)
WHERE NOT EXISTS (
  SELECT 1 FROM order_audit a WHERE a.order_id = o.order_id::uuid AND a.event = o.event
);

-- ── Demo Pine script + the 33.0 composite backtest fixture ──────────────
INSERT INTO scripts (id, user_id, name, kind) VALUES
  ('00000000-0000-4000-8000-0000000000b1', '00000000-0000-4000-8000-000000000001', 'Demo SMA Cross', 'strategy')
ON CONFLICT (id) DO NOTHING;

INSERT INTO script_versions (id, script_id, user_id, version, source, language_version, input_schema, changelog) VALUES
  ('00000000-0000-4000-8000-0000000000b2', '00000000-0000-4000-8000-0000000000b1', '00000000-0000-4000-8000-000000000001', 1,
   E'//@version=5\nstrategy("Demo SMA Cross", overlay=true)\nfast = ta.sma(close, input.int(9, "fast", minval=1, maxval=200))\nslow = ta.sma(close, input.int(21, "slow", minval=2, maxval=400))\nif ta.crossover(fast, slow)\n    strategy.entry("long", strategy.long)\nif ta.crossunder(fast, slow)\n    strategy.close("long")\n',
   5,
   '[{"name":"fast","type":"int","defaultValue":9,"min":1,"max":200},{"name":"slow","type":"int","defaultValue":21,"min":2,"max":400}]'::jsonb,
   'Initial demo fixture')
ON CONFLICT (script_id, version) DO NOTHING;

UPDATE scripts SET current_version_id = '00000000-0000-4000-8000-0000000000b2'
WHERE id = '00000000-0000-4000-8000-0000000000b1' AND current_version_id IS DISTINCT FROM '00000000-0000-4000-8000-0000000000b2';

-- Composite risk score inputs (§9.2): 12% DD (30 pts @ 40% anchor) +
-- 4/60 daily-loss days (33.3 pts @ 20% anchor) + 12% spread slippage
-- (40 pts @ 30% anchor) → 0.5×30 + 0.3×33.3 + 0.2×40 = 33.0 (low band).
INSERT INTO backtest_runs (id, user_id, script_version_id, instrument_id, timeframe, date_start, date_end,
                            venue_model, initial_capital, inputs, envelope_hash, metrics, status, created_at, finished_at) VALUES
  ('00000000-0000-4000-8000-0000000000c1', '00000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-0000000000b2', '11111111-0000-4000-8000-00000000e001', '1m',
   '2026-01-05', '2026-01-05',
   '{"spread_pips": 0.6, "commission_per_lot": 3.5, "slippage_ticks": 1, "delay_ms": 250}'::jsonb,
   10000, '{"fast": 9, "slow": 21}'::jsonb, 'demo-fixture-33.0',
   '{"max_dd_pct": 12, "daily_loss_days": 4, "daily_loss_window_days": 60, "slippage_pct_of_spread": 12}'::jsonb,
   'done', '2026-01-05T12:00:00Z', '2026-01-05T12:00:30Z')
ON CONFLICT (envelope_hash) DO NOTHING;

INSERT INTO strategy_dossiers (backtest_run_id, content) VALUES
  ('00000000-0000-4000-8000-0000000000c1',
   '{"statement": "Demo paper-to-live dossier — information only, zero pass/fail thresholds (D34-D36)."}'::jsonb)
ON CONFLICT (backtest_run_id) DO NOTHING;

-- ── Deterministic golden 1m bars for 2026-01-05 (EURUSD, paper-sim) ──────
-- Deterministic sine-based prices so every consumer sees byte-identical
-- golden data (checksums verified by tests).
INSERT INTO bars (instrument_id, timeframe, bar_ts, open, high, low, close, volume, formation_path, revision, source_connection)
SELECT '11111111-0000-4000-8000-00000000e001', '1m',
       ts,
       round(base::numeric, 5),
       round((base + 0.0006)::numeric, 5),
       round((base - 0.0006)::numeric, 5),
       round((base + 0.0002 * sin(extract(minute from ts)::numeric / 9.0))::numeric, 5),
       round((60 + 40 * abs(sin(extract(minute from ts)::numeric / 7.0)))::numeric, 2),
       'backfilled-merge', 0, 'seed'
FROM generate_series('2026-01-05T00:00:00Z'::timestamptz, '2026-01-05T23:59:00Z'::timestamptz, interval '1 minute') AS ts,
     LATERAL (SELECT 1.08432 + 0.0040 * sin(extract(minute from ts)::numeric / 30.0) AS base) b
ON CONFLICT (instrument_id, timeframe, bar_ts) DO NOTHING;

INSERT INTO bar_catalog (instrument_id, timeframe, covered_start, covered_end, resolution, golden_version, checksum) VALUES
  ('11111111-0000-4000-8000-00000000e001', '1m', '2026-01-05T00:00:00Z', '2026-01-05T23:59:00Z', '1m', 'seed-v1', 'demo-golden-eurusd-1m-2026-01-05')
ON CONFLICT (instrument_id, timeframe) DO NOTHING;

-- ── One demo alert rule (price crossing) ────────────────────────────────
INSERT INTO alert_rules (id, user_id, instrument_id, condition, severity, channels) VALUES
  ('00000000-0000-4000-8000-0000000000a2', '00000000-0000-4000-8000-000000000001',
   '11111111-0000-4000-8000-00000000e001',
   '{"kind": "price-crossing", "value": 1.09}'::jsonb,
   'warning', '{in-app, email}')
ON CONFLICT (id) DO NOTHING;
