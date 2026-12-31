/**
 * Row-level-security helpers — multi-tenant isolation from Day 1 (D13).
 *
 * User-scoped tables carry a `user_id` column and a `user_isolation`
 * policy (see migration 0016):
 *
 *   USING (user_id = current_setting('app.user_id', true)::uuid)
 *
 * Application connections run as the non-owner `emporion_app` role and set
 * `app.user_id` per transaction; a missing setting yields NULL → no rows.
 * The migration runner connects as the owner and is exempt (owners are
 * exempt unless FORCE ROW LEVEL SECURITY is set — the relay deliberately
 * writes through its own transactions with explicit user context instead).
 */
import type { Pool, PoolClient } from 'pg';

/** Tables whose rows belong to a single user and are RLS-enforced (0016). */
export const USER_SCOPED_TABLES = [
  'sessions',
  'subscriptions',
  'invoices',
  'entitlements',
  'venue_accounts',
  'credential_envelopes',
  'credential_access_log',
  'orders',
  'fills',
  'positions',
  'scripts',
  'script_versions',
  'settings_presets',
  'backtest_runs',
  'notebooks',
  'ideas',
  'competition_entries',
  'alert_rules',
  'alerts',
  'tax_lots',
  'tax_disposals',
  'portfolio_snapshots',
  'attribution_records',
  'api_keys',
  'webhooks',
  'mcp_grants',
  'wasm_plugins',
  'copy_groups',
] as const;

/**
 * Run `fn` inside a transaction with `app.user_id` set to the caller's id,
 * so every statement inside sees only that user's rows.
 */
export async function withUserContext<T>(
  pool: Pool,
  userId: string,
  fn: (client: PoolClient) => Promise<T>,
): Promise<T> {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    await client.query("SELECT set_config('app.user_id', $1, true)", [userId]);
    const result = await fn(client);
    await client.query('COMMIT');
    return result;
  } catch (error) {
    await client.query('ROLLBACK').catch(() => undefined);
    throw error;
  } finally {
    client.release();
  }
}

export interface RlsAudit {
  table: string;
  rlsEnabled: boolean;
  policyCount: number;
}

/**
 * Verify every user-scoped table has RLS enabled with its isolation policy.
 * Used by ops drills and the integration tests; returns the audit rows and
 * throws if any table is missing enforcement.
 */
export async function assertRowLevelSecurity(pool: Pool): Promise<RlsAudit[]> {
  const result = await pool.query<{ table: string; rls_enabled: boolean; policy_count: string }>(
    `
    SELECT c.relname AS table,
           c.relrowsecurity AS rls_enabled,
           COALESCE(p.n, 0)::text AS policy_count
    FROM pg_class c
    JOIN unnest($1::text[]) AS t(name) ON t.name = c.relname
    LEFT JOIN (
      SELECT tablename, count(*) AS n
      FROM pg_policies WHERE policyname = 'user_isolation' GROUP BY tablename
    ) p ON p.tablename = c.relname
    WHERE c.relnamespace = 'public'::regnamespace
  `,
    [USER_SCOPED_TABLES as unknown as string[]],
  );
  const byName = new Map(result.rows.map((row) => [row.table, row]));
  const missing = USER_SCOPED_TABLES.filter((t) => !byName.has(t));
  if (missing.length > 0) {
    throw new Error(`RLS audit: missing user-scoped tables: ${missing.join(', ')}`);
  }
  const broken = result.rows.filter((row) => !row.rls_enabled || Number(row.policy_count) < 1);
  if (broken.length > 0) {
    throw new Error(
      `RLS audit: tables without enabled RLS/user_isolation policy: ${broken
        .map((row) => row.table)
        .join(', ')}`,
    );
  }
  return result.rows.map((row) => ({
    table: row.table,
    rlsEnabled: row.rls_enabled,
    policyCount: Number(row.policy_count),
  }));
}
