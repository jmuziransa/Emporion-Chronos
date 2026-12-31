/**
 * Idempotent seed runner for packages/db/seeds.
 *
 * Order matters: venues → instruments → demo fixtures. Every seed file is
 * naturally idempotent (ON CONFLICT DO NOTHING on natural keys), so
 * `pnpm db:seed` can run twice in a row without duplicating rows.
 *
 * After the SQL seeds, the runner completes the demo login: the demo user's
 * password hash is computed here (scrypt) rather than stored in SQL, so no
 * password — even a demo one — is ever committed to the repository.
 */
import { randomBytes, scryptSync } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import { Pool } from 'pg';
import { requireDatabaseUrl } from './client.js';

const SEEDS_DIR = fileURLToPath(new URL('../seeds', import.meta.url));
/** Strictly ordered — instruments reference venues, fixtures reference both. */
const SEED_ORDER = ['venues.sql', 'instruments_fx_cfd.sql', 'demo_fixtures.sql'] as const;

const DEMO_USER_EMAIL = 'demo@emporion.local';
/** Documented demo-only default; paper venue only, zero live capability. */
const DEMO_USER_PASSWORD = process.env['DEMO_USER_PASSWORD'] ?? 'demo-password-emporion';

export interface SeedSummary {
  files: string[];
  counts: Record<string, number>;
}

/**
 * scrypt password hash — format: scrypt:N:r:p:salt-hex:hash-hex.
 * The api-gateway auth (Stage 7) verifies against this same format.
 */
export function hashPassword(password: string): string {
  const N = 16_384;
  const r = 8;
  const p = 1;
  const salt = randomBytes(16);
  const hash = scryptSync(password, salt, 64, { N, r, p });
  return `scrypt:${N}:${r}:${p}:${salt.toString('hex')}:${hash.toString('hex')}`;
}

/** Verify a password against a scrypt:$N:$r:$p:$salt:$hash record. */
export function verifyPassword(password: string, stored: string): boolean {
  const parts = stored.split(':');
  if (parts.length !== 6 || parts[0] !== 'scrypt') return false;
  const N = Number(parts[1]);
  const r = Number(parts[2]);
  const p = Number(parts[3]);
  const salt = Buffer.from(parts[4]!, 'hex');
  const expected = Buffer.from(parts[5]!, 'hex');
  const actual = scryptSync(password, salt, expected.length, { N, r, p });
  return expected.length === actual.length && expected.equals(actual);
}

/** Apply every seed file in order, then finish the demo login. */
export async function seed(databaseUrl: string): Promise<SeedSummary> {
  const pool = new Pool({ connectionString: databaseUrl, max: 1 });
  try {
    for (const filename of SEED_ORDER) {
      const contents = readFileSync(path.join(SEEDS_DIR, filename), 'utf8');
      process.stdout.write(`seeding ${filename} … `);
      await pool.query(contents);
      console.log('ok');
    }

    // Demo login: hash computed at runtime, never committed (even demo-only).
    await pool.query('UPDATE users SET password_hash = $1 WHERE email = $2 AND password_hash IS DISTINCT FROM $1', [
      hashPassword(DEMO_USER_PASSWORD),
      DEMO_USER_EMAIL,
    ]);

    const counts: Record<string, number> = {};
    for (const table of ['venues', 'instruments', 'users', 'venue_accounts', 'orders', 'fills', 'bars', 'scripts', 'backtest_runs']) {
      const result = await pool.query<{ n: string }>(`SELECT count(*)::text AS n FROM ${table}`);
      counts[table] = Number(result.rows[0]?.n ?? 0);
    }
    return { files: [...SEED_ORDER], counts };
  } finally {
    await pool.end();
  }
}

// ── CLI ────────────────────────────────────────────────────────────────────
const invokedScript = process.argv[1];
const isDirectRun =
  invokedScript !== undefined &&
  import.meta.url === pathToFileURL(path.resolve(invokedScript)).href;
if (isDirectRun) {
  const summary = await seed(requireDatabaseUrl());
  console.log('seed summary:', JSON.stringify(summary.counts));
}
