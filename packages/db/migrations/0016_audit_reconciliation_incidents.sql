-- 0016 — Audit chain anchors, reconciliation, incidents + the cross-cutting
-- security posture: RLS policies, append-only grants, app-role grants
-- (§23.4, §24.2, §55.1–55.7, §63, D13).

CREATE TABLE audit_chain_anchors (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  anchored_at  timestamptz NOT NULL DEFAULT now(),
  head_hash    text NOT NULL,
  prev_anchor  text NOT NULL DEFAULT 'genesis',
  location     text NOT NULL,
  verified_at  timestamptz
);

-- Reconciliation: runs every 60s per venue (<30s pass, <0.5% disagreement
-- target). Compares relay ledger, Postgres positions, venue truth;
-- corrects platform → venue truth only, never reverses; every correction
-- hash-chains into relay_events with a truth label (§24.2, §55.1).
CREATE TABLE reconciliation_runs (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  venue_account_id  uuid NOT NULL REFERENCES venue_accounts (id),
  started_at        timestamptz NOT NULL DEFAULT now(),
  finished_at       timestamptz,
  status            text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'failed')),
  disagreement_pct  numeric(8, 4)
);
CREATE INDEX reconciliation_runs_account_idx ON reconciliation_runs (venue_account_id, started_at DESC);

CREATE TABLE reconciliation_diffs (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id       uuid NOT NULL REFERENCES reconciliation_runs (id),
  kind         text NOT NULL CHECK (kind IN ('orphan', 'stale', 'quantity_mismatch', 'unknown_fill')),
  order_id     uuid REFERENCES orders (id),
  position_id  uuid REFERENCES positions (id),
  detail       jsonb NOT NULL DEFAULT '{}'::jsonb,
  truth_label  text NOT NULL CHECK (truth_label IN ('declared', 'inferred')),
  resolved_at  timestamptz,
  resolution  jsonb
);
CREATE INDEX reconciliation_diffs_run_idx ON reconciliation_diffs (run_id, kind);

CREATE TABLE incidents (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind         text NOT NULL,
  -- Severity ladder (§64.5): S1 money-wrong … S4 other.
  severity     text NOT NULL CHECK (severity IN ('S1', 'S2', 'S3', 'S4')),
  title        text NOT NULL,
  opened_at    timestamptz NOT NULL DEFAULT now(),
  resolved_at  timestamptz,
  root_cause   text NOT NULL DEFAULT '',
  action_items jsonb NOT NULL DEFAULT '[]'::jsonb
);

-- ── Row-level security: user isolation on every user-scoped table ────────
-- Multi-tenant isolation from Day 1 (D13). The app role sets app.user_id
-- per transaction (see packages/db/src/rls-helpers.ts); a missing setting
-- yields NULL → zero rows. Owners/migration role are exempt by default.

ALTER TABLE sessions              ENABLE ROW LEVEL SECURITY;
ALTER TABLE subscriptions         ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices             ENABLE ROW LEVEL SECURITY;
ALTER TABLE entitlements          ENABLE ROW LEVEL SECURITY;
ALTER TABLE venue_accounts        ENABLE ROW LEVEL SECURITY;
ALTER TABLE credential_envelopes  ENABLE ROW LEVEL SECURITY;
ALTER TABLE credential_access_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders                ENABLE ROW LEVEL SECURITY;
ALTER TABLE fills                 ENABLE ROW LEVEL SECURITY;
ALTER TABLE positions             ENABLE ROW LEVEL SECURITY;
ALTER TABLE scripts              ENABLE ROW LEVEL SECURITY;
ALTER TABLE script_versions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE settings_presets      ENABLE ROW LEVEL SECURITY;
ALTER TABLE backtest_runs         ENABLE ROW LEVEL SECURITY;
ALTER TABLE notebooks             ENABLE ROW LEVEL SECURITY;
ALTER TABLE ideas                 ENABLE ROW LEVEL SECURITY;
ALTER TABLE competition_entries   ENABLE ROW LEVEL SECURITY;
ALTER TABLE alert_rules           ENABLE ROW LEVEL SECURITY;
ALTER TABLE alerts                ENABLE ROW LEVEL SECURITY;
ALTER TABLE tax_lots              ENABLE ROW LEVEL SECURITY;
ALTER TABLE tax_disposals         ENABLE ROW LEVEL SECURITY;
ALTER TABLE portfolio_snapshots   ENABLE ROW LEVEL SECURITY;
ALTER TABLE attribution_records   ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_keys              ENABLE ROW LEVEL SECURITY;
ALTER TABLE webhooks              ENABLE ROW LEVEL SECURITY;
ALTER TABLE mcp_grants            ENABLE ROW LEVEL SECURITY;
ALTER TABLE wasm_plugins          ENABLE ROW LEVEL SECURITY;
ALTER TABLE copy_groups           ENABLE ROW LEVEL SECURITY;

CREATE POLICY user_isolation ON sessions              USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON subscriptions         USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON invoices             USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON entitlements          USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON venue_accounts        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON credential_envelopes  USING (owner_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON credential_access_log USING (accessed_by_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON orders                USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON fills                 USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON positions             USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON scripts              USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON script_versions      USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON settings_presets      USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON backtest_runs         USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON notebooks             USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON ideas                 USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON competition_entries   USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON alert_rules           USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON alerts                USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON tax_lots              USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON tax_disposals         USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON portfolio_snapshots   USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON attribution_records  USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON api_keys              USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON webhooks              USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON mcp_grants            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON wasm_plugins          USING (publisher_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY user_isolation ON copy_groups           USING (leader_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);

-- ── Grants for the application role ──────────────────────────────────────
-- The app connects as emporion_app (NOT the owner) so RLS is enforced. The
-- role is created idempotently here so a fresh database (CI service,
-- compose boot, local dev) never depends on out-of-band provisioning.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emporion_app') THEN
    CREATE ROLE emporion_app LOGIN;
  END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO emporion_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON
  users, sessions, roles, user_roles, plans, plan_limits, subscriptions,
  invoices, entitlements, workspaces, workspace_members,
  instruments, venue_calendars, venue_holidays, venue_accounts, venue_attestations,
  symbol_universe,
  bar_catalog, rollup_jobs, corporate_actions,
  dq_instrument_state, instrument_quality_events, gap_records,
  news_sources, news_events, gdelt_events, fred_series, fred_observations,
  economic_events,
  orders, positions, ledger_accounts, ledger_entries,
  relay_rules, idempotency_keys, kill_switches, order_audit,
  copy_groups, copy_group_members, copy_legs, copy_rules, leg_baselines,
  netted_shadows, deferred_intents,
  scripts, script_versions, script_version_edges, settings_presets, pine_runs,
  backtest_runs, walk_forward_folds, monte_carlo_runs, strategy_dossiers,
  notebooks, notebook_snapshots, script_listings, ideas, competitions,
  competition_entries,
  portfolio_snapshots, attribution_records, tax_lots, tax_disposals,
  alert_rules, alerts, alert_deliveries, quiet_hours,
  api_keys, webhooks, webhook_deliveries, mcp_grants, agent_proposals, wasm_plugins,
  reconciliation_runs, reconciliation_diffs, incidents, audit_chain_anchors,
  venues
TO emporion_app;

-- Append-only surfaces: reads and inserts only.
GRANT SELECT, INSERT ON relay_events TO emporion_app;
GRANT SELECT, INSERT ON copy_events TO emporion_app;
GRANT SELECT, INSERT ON credential_access_log TO emporion_app;

-- bars/fills: hypertables on Timescale, or partitioned parents + their
-- DEFAULT partitions in the fallback path — grant what exists.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON bars, fills TO emporion_app;
  ELSE
    GRANT SELECT, INSERT, UPDATE, DELETE ON bars, bars_default, fills, fills_default TO emporion_app;
  END IF;
END
$$;

-- Internal bookkeeping: the runner writes it; the app may read it.
GRANT SELECT ON schema_migrations TO emporion_app;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO emporion_app;

-- Future tables created by later migrations inherit sane defaults.
ALTER DEFAULT PRIVILEGES FOR ROLE emporion IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO emporion_app;
ALTER DEFAULT PRIVILEGES FOR ROLE emporion IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO emporion_app;
