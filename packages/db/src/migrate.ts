/**
 * Idempotent migration runner for packages/db/migrations (0001–0016).
 *
 * - Applies each numbered migration exactly once, in filename order, each
 *   inside its own transaction.
 * - Records version + sha256 checksum in `schema_migrations`.
 * - Holds a Postgres advisory lock for the run so concurrent invocations
 *   cannot interleave (the runner is the only writer during deploys).
 * - `tsx src/migrate.ts --status` prints the applied/pending table.
 *
 * Re-running after everything is applied is a clean no-op — `pnpm db:migrate`
 * can run twice in a row safely.
 */
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import { Pool } from 'pg';
import type { PoolClient } from 'pg';
import { requireDatabaseUrl } from './client.js';

/** Anything that can run queries: a Pool or a checked-out client. */
type QueryExecutor = Pool | PoolClient;

const MIGRATIONS_DIR = fileURLToPath(new URL('../migrations', import.meta.url));
const ADVISORY_LOCK_KEY = "hashtext(current_database() || ':emporion-db-migrations')";

export interface AppliedMigration {
  version: number;
  name: string;
  checksum: string;
  applied_at: Date;
}

export interface MigrateSummary {
  applied: number;
  pending: number;
  total: number;
}

interface MigrationFile {
  version: number;
  name: string;
  filename: string;
  contents: string;
}

function loadMigrationFiles(): MigrationFile[] {
  const files = readdirSync(MIGRATIONS_DIR)
    .filter((f) => f.endsWith('.sql'))
    .sort();
  const migrations: MigrationFile[] = [];
  let previousVersion = 0;
  for (const filename of files) {
    const match = filename.match(/^(\d{4})_.+\.sql$/);
    if (!match) {
      throw new Error(`migration file '${filename}' must be named NNNN_description.sql`);
    }
    const version = Number(match[1]);
    if (version <= previousVersion) {
      throw new Error(`migration versions must be strictly increasing: ${filename}`);
    }
    previousVersion = version;
    migrations.push({
      version,
      name: filename.replace(/\.sql$/, ''),
      filename,
      contents: readFileSync(path.join(MIGRATIONS_DIR, filename), 'utf8'),
    });
  }
  return migrations;
}

async function ensureSchemaMigrations(executor: QueryExecutor): Promise<void> {
  await executor.query(`
    CREATE TABLE IF NOT EXISTS schema_migrations (
      version     integer PRIMARY KEY,
      name        text NOT NULL,
      checksum    text NOT NULL,
      applied_at  timestamptz NOT NULL DEFAULT now(),
      applied_by  text NOT NULL DEFAULT current_user
    )
  `);
}

async function listApplied(executor: QueryExecutor): Promise<AppliedMigration[]> {
  const result = await executor.query<{
    version: number;
    name: string;
    checksum: string;
    applied_at: Date;
  }>(
    'SELECT version, name, checksum, applied_at FROM schema_migrations ORDER BY version',
  );
  return result.rows.map((row: { version: number; name: string; checksum: string; applied_at: Date }) => ({ ...row }));
}

function checksumOf(contents: string): string {
  return createHash('sha256').update(contents, 'utf8').digest('hex');
}

/** Apply all pending migrations. Safe to call repeatedly. */
export async function migrate(databaseUrl: string): Promise<MigrateSummary> {
  const files = loadMigrationFiles();
  // max: 2 — one for the advisory lock client, one for the migration transactions.
  const pool = new Pool({ connectionString: databaseUrl, max: 2 });
  const lockClient = await pool.connect();
  try {
    await lockClient.query(`SELECT pg_advisory_lock(${ADVISORY_LOCK_KEY})`);
    await ensureSchemaMigrations(lockClient);
    const applied = new Map(
      (await listApplied(lockClient)).map((m) => [m.version, m]),
    );

    let appliedCount = 0;
    for (const file of files) {
      const existing = applied.get(file.version);
      if (existing) {
        if (existing.checksum !== checksumOf(file.contents)) {
          throw new Error(
            `migration ${file.name} was previously applied with a different checksum — ` +
              'never edit an applied migration; add a new numbered one instead',
          );
        }
        continue;
      }
      process.stdout.write(`applying ${file.name} … `);
      const tx = await pool.connect();
      try {
        await tx.query('BEGIN');
        await tx.query(file.contents);
        await tx.query('INSERT INTO schema_migrations (version, name, checksum) VALUES ($1, $2, $3)', [
          file.version,
          file.name,
          checksumOf(file.contents),
        ]);
        await tx.query('COMMIT');
        console.log('ok');
      } catch (error) {
        await tx.query('ROLLBACK').catch(() => undefined);
        throw new Error(`migration ${file.name} failed: ${(error as Error).message}`, { cause: error });
      } finally {
        tx.release();
      }
      appliedCount += 1;
    }

    const summary: MigrateSummary = {
      applied: appliedCount,
      pending: files.length - applied.size - appliedCount,
      total: files.length,
    };
    if (appliedCount === 0) {
      console.log(`database is up to date (${files.length} migration(s) applied)`);
    } else {
      console.log(`applied ${appliedCount} migration(s), ${summary.pending} pending`);
    }
    return summary;
  } finally {
    await lockClient.query(`SELECT pg_advisory_unlock(${ADVISORY_LOCK_KEY})`).catch(() => undefined);
    lockClient.release();
    await pool.end();
  }
}

/** Print the applied/pending table without changing anything. */
export async function migrationStatus(databaseUrl: string): Promise<void> {
  const files = loadMigrationFiles();
  const pool = new Pool({ connectionString: databaseUrl, max: 1 });
  try {
    await ensureSchemaMigrations(pool);
    const applied = new Map((await listApplied(pool)).map((m) => [m.version, m]));
    for (const file of files) {
      const state = applied.has(file.version) ? 'applied' : 'PENDING';
      console.log(`${String(file.version).padStart(4, '0')}  ${state.padEnd(8)}  ${file.name}`);
    }
  } finally {
    await pool.end();
  }
}

// ── CLI ────────────────────────────────────────────────────────────────────
const invokedScript = process.argv[1];
const isDirectRun =
  invokedScript !== undefined && import.meta.url === pathToFileURL(path.resolve(invokedScript)).href;
if (isDirectRun) {
  const url = requireDatabaseUrl();
  if (process.argv.includes('--status')) {
    await migrationStatus(url);
  } else {
    const summary = await migrate(url);
    if (summary.pending > 0) {
      process.exitCode = 1;
    }
  }
}
