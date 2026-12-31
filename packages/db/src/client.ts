/**
 * Postgres connection helper for the Emporion Chronos data plane.
 *
 * The database is the source of record (Tier 4): Postgres owns every domain
 * table; Redis is a hot cache that is rebuilt FROM Postgres; Parquet is the
 * immutable cold archive. A Postgres outage halts all trading relay-wide
 * (record outranks availability, §24.1) while Redis serves read-only charts.
 */
import { Pool, type PoolClient, type PoolConfig } from 'pg';

export interface DbPoolOptions extends Partial<PoolConfig> {
  /** Logical application name for pg_stat_activity forensics. */
  applicationName?: string;
}

/** Validate and create the shared connection pool. */
export function createDbPool(connectionString: string, options: DbPoolOptions = {}): Pool {
  if (typeof connectionString !== 'string' || !/^(postgres|postgresql):\/\//.test(connectionString)) {
    throw new TypeError('createDbPool: DATABASE_URL must be a postgres:// or postgresql:// connection string');
  }
  return new Pool({
    connectionString,
    application_name: options.applicationName ?? 'emporion',
    max: options.max ?? 10,
    idleTimeoutMillis: options.idleTimeoutMillis ?? 30_000,
    connectionTimeoutMillis: options.connectionTimeoutMillis ?? 10_000,
  });
}

/**
 * Run `fn` inside a transaction on a dedicated client. Rethrows after
 * ROLLBACK. This is the base for all relay ledger writes — the relay is the
 * serializer per account (§45.14) and its writes are transactional.
 */
export async function withTransaction<T>(
  pool: Pool,
  fn: (client: PoolClient) => Promise<T>,
): Promise<T> {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const result = await fn(client);
    await client.query('COMMIT');
    return result;
  } catch (error) {
    try {
      await client.query('ROLLBACK');
    } catch {
      // connection is unusable; release will discard it
    }
    throw error;
  } finally {
    client.release();
  }
}

/** Liveness probe used by the health route and compose healthchecks. */
export async function healthCheck(pool: Pool): Promise<boolean> {
  const result = await pool.query<{ ok: number }>('SELECT 1 AS ok');
  return result.rows[0]?.ok === 1;
}

/** Resolve the DATABASE_URL, failing loudly and early. */
export function requireDatabaseUrl(): string {
  const url = process.env['DATABASE_URL'];
  if (!url || !/^(postgres|postgresql):\/\//.test(url)) {
    throw new Error(
      'DATABASE_URL must be set to a postgres:// connection string (see .env.example)',
    );
  }
  return url;
}

/**
 * Derive a connection to the server's maintenance database (`postgres`)
 * from any DATABASE_URL — used by tooling that must CREATE/DROP databases
 * (the migrate test harness, CI bootstrapping).
 */
export function maintenanceUrl(connectionString: string): string {
  const parsed = new URL(connectionString);
  parsed.pathname = '/postgres';
  return parsed.toString();
}
