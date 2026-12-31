/**
 * Integration tests for the full data plane (Stage 2 Done Check).
 *
 * Boots a FRESH database (drop + create), migrates, seeds, and then
 * verifies: idempotency of migrate + seed, the ~85-table schema, the
 * gdelt_events contract, the worked demo fixtures, RLS tenant isolation,
 * and append-only enforcement on relay_events.
 *
 * Requires a live Postgres at DATABASE_URL (CI provides a
 * timescale/timescaledb service; local dev uses the extracted PG17 —
 * see docs/runbooks later stages or the project README).
 */
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { Pool } from 'pg';
import { migrate } from '../src/migrate.js';
import { hashPassword, seed, verifyPassword } from '../src/seed.js';
import { assertRowLevelSecurity } from '../src/rls-helpers.js';
import { maintenanceUrl } from '../src/client.js';

const TEST_URL =
  process.env['DATABASE_URL'] ?? 'postgres://emporion:emporion@127.0.0.1:55432/emporion_test';

/** 16 migrations × domain tables, excluding internal bookkeeping. */
const EXPECTED_DOMAIN_TABLES = 85;
const DEMO_USER = '00000000-0000-4000-8000-000000000001';
const OTHER_USER = '00000000-0000-4000-8000-00000000ff01';

let pool: Pool;
let firstSeedCounts: Record<string, number> = {};
let hasTimescale = false;

async function recreateDatabase(): Promise<void> {
  const admin = new Pool({ connectionString: maintenanceUrl(TEST_URL), max: 1 });
  const dbname = new URL(TEST_URL).pathname.replace(/^\//, '');
  await admin.query(`DROP DATABASE IF EXISTS ${dbname} WITH (FORCE)`);
  await admin.query(`CREATE DATABASE ${dbname} OWNER emporion`);
  await admin.end();
}

beforeAll(async () => {
  await recreateDatabase();
  const summary = await migrate(TEST_URL);
  expect(summary.pending).toBe(0);
  const first = await seed(TEST_URL);
  firstSeedCounts = first.counts;
  const ext = await new Pool({ connectionString: TEST_URL, max: 1 }).query(
    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') AS has_ts",
  );
  hasTimescale = ext.rows[0]?.has_ts === true;
  pool = new Pool({ connectionString: TEST_URL, max: 4 });
}, 240_000);

afterAll(async () => {
  await pool?.end();
});

describe('migrate + seed idempotency (Done Check: runs cleanly twice)', () => {
  it('second migrate run is a clean no-op', async () => {
    const second = await migrate(TEST_URL);
    expect(second.applied).toBe(0);
    expect(second.pending).toBe(0);
  });

  it('second seed run changes no row counts', async () => {
    await seed(TEST_URL);
    const second = await seed(TEST_URL);
    for (const [table, count] of Object.entries(second.counts)) {
      expect(count, `table ${table}`).toBe(firstSeedCounts[table]);
    }
  });
});

describe('schema: all ~60 (actual: 85) domain tables exist', () => {
  it('public schema holds exactly the expected domain tables', async () => {
    const result = await pool.query<{ table_name: string }>(`
      SELECT table_name
      FROM information_schema.tables
      WHERE table_schema = 'public'
        AND table_type = 'BASE TABLE'
        AND table_name <> 'schema_migrations'
        AND table_name NOT LIKE '%\\_default' ESCAPE '\\'
      ORDER BY table_name
    `);
    expect(result.rows.length).toBe(EXPECTED_DOMAIN_TABLES);
  });

  it('gdelt_events exists with the fixed spelling and full contract', async () => {
    const columns = await pool.query<{ column_name: string }>(`
      SELECT column_name FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = 'gdelt_events'
    `);
    const names = columns.rows.map((r) => r.column_name);
    for (const required of ['provider', 'external_id', 'event_time', 'tone', 'ingested_at']) {
      expect(names).toContain(required);
    }
    // The legacy typo spelling must NOT exist as a table.
    const typo = await pool.query(
      "SELECT to_regclass('public.gdel_events') AS t",
    );
    expect(typo.rows[0]?.t).toBeNull();
    // Uniqueness per (provider, external_id) + event_time & tone indexes.
    const uniqueIdx = await pool.query(`
      SELECT COUNT(*)::int AS n FROM pg_indexes
      WHERE tablename = 'gdelt_events' AND indexdef LIKE '%UNIQUE%(provider, external_id)%'
    `);
    expect(uniqueIdx.rows[0]?.n).toBeGreaterThanOrEqual(1);
    const idxNames = await pool.query(`
      SELECT indexname FROM pg_indexes WHERE tablename = 'gdelt_events'
    `);
    const idxList = idxNames.rows.map((r) => r.indexname);
    expect(idxList.some((n) => n.includes('event_time'))).toBe(true);
    expect(idxList.some((n) => n.includes('tone'))).toBe(true);
  });

  it('bars & fills are hypertables on Timescale, partitioned tables otherwise', async () => {
    if (hasTimescale) {
      const hypertables = await pool.query<{ hypertable_name: string }>(
        "SELECT hypertable_name FROM _timescaledb_catalog.hypertable WHERE hypertable_schema = 'public'",
      );
      const names = hypertables.rows.map((r) => r.hypertable_name);
      expect(names).toContain('bars');
      expect(names).toContain('fills');
    } else {
      const partitioned = await pool.query<{ relname: string }>(`
        SELECT c.relname FROM pg_class c
        JOIN pg_partitioned_table pt ON pt.partrelid = c.oid
        WHERE c.relnamespace = 'public'::regnamespace
      `);
      const names = partitioned.rows.map((r) => r.relname);
      expect(names).toContain('bars');
      expect(names).toContain('fills');
      const defaults = await pool.query<{ relname: string }>(`
        SELECT c.relname FROM pg_class c
        WHERE c.relnamespace = 'public'::regnamespace AND c.relname IN ('bars_default', 'fills_default')
      `);
      expect(defaults.rows.length).toBe(2);
    }
  });
});

describe('worked demo fixtures', () => {
  it('carries the $10k / 1% / 15-pip EURUSD → 66,000-unit (0.66 lot) fixture', async () => {
    const order = await pool.query(
      "SELECT qty, limit_price, stop_loss, filled_qty, avg_fill_price, state FROM orders WHERE idempotency_key = 'demo-worked-order-001'",
    );
    const row = order.rows[0];
    expect(row).toBeDefined();
    expect(Number(row.qty)).toBe(66000);
    expect(Number(row.filled_qty)).toBe(66000);
    expect(Number(row.avg_fill_price)).toBeCloseTo(1.08432, 5);
    expect(row.state).toBe('filled');
    // Risk: 15 pips × 0.0001 × 66,000 = $99 (≤ the $100 = 1% budget).
    const riskPerUnit = (Number(row.avg_fill_price) - Number(row.stop_loss));
    expect(Math.round(riskPerUnit * 66000)).toBe(99);
    // Notional $71,565 and margin $2,386 @ 30× (the plan's worked numbers).
    const notional = 66000 * Number(row.avg_fill_price);
    expect(Math.round(notional)).toBe(71565);
    expect(Math.round(notional / 30)).toBe(2386);
  });

  it('ledger balances: $10,000 capital, cash minus $0.35 commission', async () => {
    const accounts = await pool.query(
      'SELECT owner_ref, balance FROM ledger_accounts ORDER BY owner_ref',
    );
    const byOwner = new Map(accounts.rows.map((r) => [r.owner_ref as string, Number(r.balance)]));
    expect(byOwner.get('DEMO-PAPER-001:cash')).toBeCloseTo(9999.65, 2);
    expect(byOwner.get('DEMO-PAPER-001:capital')).toBeCloseTo(10000, 2);
    expect(byOwner.get('DEMO-PAPER-001:fees')).toBeCloseTo(0.35, 2);
  });

  it('seeds the 33.0 composite-score backtest fixture inputs', async () => {
    const run = await pool.query(
      "SELECT metrics, initial_capital FROM backtest_runs WHERE envelope_hash = 'demo-fixture-33.0'",
    );
    const metrics = run.rows[0]?.metrics;
    expect(metrics).toMatchObject({
      max_dd_pct: 12,
      daily_loss_days: 4,
      daily_loss_window_days: 60,
      slippage_pct_of_spread: 12,
    });
    expect(Number(run.rows[0]?.initial_capital)).toBe(10000);
    // Expected composite (Stage 10 computes it): 0.5×30 + 0.3×33.3 + 0.2×40 = 33.0.
    const ddPts = (metrics.max_dd_pct / 40) * 100;
    const dlPts = (metrics.daily_loss_days / metrics.daily_loss_window_days / 0.2) * 100;
    const slipPts = (metrics.slippage_pct_of_spread / 30) * 100;
    expect(0.5 * ddPts + 0.3 * dlPts + 0.2 * slipPts).toBeCloseTo(33.0, 1);
  });

  it('seeds 1,440 deterministic golden 1m bars for 2026-01-05', async () => {
    const bars = await pool.query<{ n: string }>(
      "SELECT count(*)::text AS n FROM bars WHERE timeframe = '1m'",
    );
    expect(Number(bars.rows[0]?.n)).toBe(1440);
    const first = await pool.query(
      "SELECT open, high, low, close FROM bars WHERE timeframe='1m' ORDER BY bar_ts LIMIT 1",
    );
    const row = first.rows[0];
    expect(Number(row.open)).toBeCloseTo(1.08432, 5);
    expect(Number(row.high)).toBeCloseTo(1.08492, 5);
    expect(Number(row.low)).toBeCloseTo(1.08372, 5);
  });

  it('hashes and verifies the demo password with scrypt', () => {
    const hash = hashPassword('correct-horse');
    expect(hash.startsWith('scrypt:')).toBe(true);
    expect(verifyPassword('correct-horse', hash)).toBe(true);
    expect(verifyPassword('wrong-horse', hash)).toBe(false);
  });

  it('marks cTrader and DXtrade as demand-gated venues', async () => {
    const gated = await pool.query(
      'SELECT id FROM venues WHERE demand_gated = true ORDER BY id',
    );
    expect(gated.rows.map((r) => r.id)).toEqual(['ctrader', 'dxtrade']);
  });
});

describe('multi-tenant isolation (D13)', () => {
  beforeAll(async () => {
    // A second tenant with one order of their own.
    await pool.query(
      "INSERT INTO users (id, email, display_name) VALUES ($1, 'other@emporion.local', 'Other Trader') ON CONFLICT (email) DO NOTHING",
      [OTHER_USER],
    );
    await pool.query(
      `INSERT INTO orders (id, user_id, venue_account_id, venue_id, source_kind, instrument_id,
                           side, type, qty, state, filled_qty, idempotency_key)
       VALUES ('00000000-0000-4000-8000-00000000ff02', $1,
               '00000000-0000-4000-8000-00000000a001', 'paper-sim', 'manual-ticket',
               '11111111-0000-4000-8000-00000000e001', 'sell', 'market', 1000, 'filled', 1000,
               'other-user-order-001')
       ON CONFLICT (idempotency_key) DO NOTHING`,
      [OTHER_USER],
    );
  });

  it('asserts RLS is enabled with the user_isolation policy on every scoped table', async () => {
    const audit = await assertRowLevelSecurity(pool);
    expect(audit.length).toBeGreaterThanOrEqual(28);
  });

  it('the app role only sees rows belonging to the current app.user_id', async () => {
    const client = await pool.connect();
    try {
      await client.query('SET ROLE emporion_app');

      await client.query("SELECT set_config('app.user_id', $1, false)", [DEMO_USER]);
      const demoCount = await client.query<{ n: string }>('SELECT count(*)::text AS n FROM orders');
      expect(Number(demoCount.rows[0]?.n)).toBe(1);

      await client.query("SELECT set_config('app.user_id', $1, false)", [OTHER_USER]);
      const otherCount = await client.query<{ n: string }>('SELECT count(*)::text AS n FROM orders');
      expect(Number(otherCount.rows[0]?.n)).toBe(1);
      const otherIds = await client.query('SELECT idempotency_key FROM orders');
      expect(otherIds.rows.map((r) => r.idempotency_key)).toEqual(['other-user-order-001']);

      // A malformed/empty setting fails closed: zero rows, never someone
      // else's (NULLIF hardening in the policy).
      await client.query("SELECT set_config('app.user_id', '', false)");
      const noneCount = await client.query<{ n: string }>('SELECT count(*)::text AS n FROM orders');
      expect(Number(noneCount.rows[0]?.n)).toBe(0);
    } finally {
      await client.query('RESET ROLE');
      client.release();
    }
  });

  it('relay_events is append-only — mutation raises regardless of role', async () => {
    await pool.query(
      `INSERT INTO relay_events (id, kind, payload, prev_hash, chained_hash)
       VALUES ('00000000-0000-4000-8000-00000000ff03', 'test', '{"ok": true}', 'genesis', 'chain0')
       ON CONFLICT (id) DO NOTHING`,
    );
    await expect(
      pool.query("UPDATE relay_events SET payload = '{\"tampered\": true}'::jsonb WHERE id = '00000000-0000-4000-8000-00000000ff03'"),
    ).rejects.toThrow(/append-only/i);
    await expect(
      pool.query("DELETE FROM relay_events WHERE id = '00000000-0000-4000-8000-00000000ff03'"),
    ).rejects.toThrow(/append-only/i);
  });
});
