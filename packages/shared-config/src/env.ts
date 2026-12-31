/**
 * Environment parsing (Zod) — mirrors .env.example at the repo root.
 *
 * Real secrets are NEVER committed (gitleaks + CI enforce this); the
 * boot-env KEK is provided by the environment only and is never written
 * to Postgres, Redis, or logs (D17). Contextual groups (vault, monitor)
 * are additionally exported as strict schemas so the services that need
 * them can fail fast with precise error lists.
 */
import { z } from 'zod';

const envBoolean = (defaultValue: boolean) =>
  z
    .string()
    .refine((v) => v === 'true' || v === 'false', 'must be "true" or "false"')
    .transform((v) => v === 'true')
    .default(defaultValue);

const envPort = z.coerce.number().int().min(1).max(65_535);
const envPositiveInt = z.coerce.number().int().positive();
const envPct = z.coerce.number().min(0).max(100);
const envUrl = z.string().url();

/**
 * 32-byte KEK, base64-encoded. `openssl rand -base64 32` yields exactly 43
 * base64 characters plus one '=' pad character — checked without pulling
 * in Node types so the package stays environment-agnostic.
 */
const envBase64Key32 = z
  .string()
  .regex(/^[A-Za-z0-9+/]{43}=$/, 'must be base64 encoding exactly 32 bytes (openssl rand -base64 32)');

/* ── Field schemas (shared between the flat Env and the strict groups) ── */

const NODE_ENV_F = z.enum(['development', 'test', 'production']).default('development');
const LOG_LEVEL_F = z.enum(['debug', 'info', 'warn', 'error']).default('info');
const DATABASE_URL_F = z.string().min(1, 'DATABASE_URL is required');
const REDIS_URL_F = z.string().min(1, 'REDIS_URL is required');
const HTTP_PORT_F = envPort.default(8080);
const EXECUTION_RELAY_BIND_F = z.string().default('127.0.0.1:7788');
const EXECUTION_RELAY_URL_F = envUrl.default('http://127.0.0.1:7788');

const VAULT_KEK_BASE64_F = envBase64Key32;
const VAULT_KEK_ID_F = z.string().min(1).default('kek-0001');
const VAULT_DEK_ROTATION_DAYS_F = envPositiveInt.default(90);
const VAULT_TOKEN_REFRESH_GUARD_WINDOW_MIN_F = envPositiveInt.default(30);

const PARQUET_ARCHIVE_PATH_F = z.string().min(1).default('/var/lib/emporion/parquet');
const PARQUET_DISK_ALERT_PCT_F = envPct.default(75);
const TIMESCALE_HOT_WINDOW_DAYS_F = envPositiveInt.default(90);
const QUOTE_PROXY_CACHE_MS_F = envPositiveInt.default(300_000);

const GDELT_BASE_URL_F = envUrl.default('https://api.gdeltproject.org/api/v2/doc');
const FRED_BASE_URL_F = envUrl.default('https://api.stlouisfed.org/fred');
const FRED_API_KEY_F = z.string().optional();

const AI_LLM_API_KEY_F = z.string().optional();
const AI_MONTHLY_COST_CAP_USD_F = envPositiveInt.default(50);

const MONITOR_EMBED_URL_F = envUrl.default('http://localhost:3080');
const MONITOR_REDIS_PASSWORD_F = z.string().min(1);
const MONITOR_REDIS_TOKEN_F = z.string().min(1);
const WM_SESSION_SECRET_F = z.string().min(1);
const RELAY_SHARED_SECRET_F = z.string().min(1);

const FEATURE_CTRADER_ENABLED_F = envBoolean(false);
const FEATURE_DXTRADE_ENABLED_F = envBoolean(false);
const DEMAND_GATE_ATTEMPT_THRESHOLD_F = envPositiveInt.default(50);
const DEMAND_GATE_WINDOW_DAYS_F = envPositiveInt.default(90);
const DEMAND_GATE_FUNDED_PARTNER_USERS_F = envPositiveInt.default(10);

const FEATURE_TELEGRAM_ALERTS_F = envBoolean(false);
const FEATURE_MOBILE_PUSH_F = envBoolean(false);

const FREE_TIER_MAX_LIVE_VENUE_CONNECTIONS_F = envPositiveInt.default(1);

/** Demo login password (seeded demo@emporion.local — paper venue only). */
const DEMO_USER_PASSWORD_F = z.string().min(8).default('demo-password-emporion');
/** Postgres container password for infra/docker/docker-compose.yml. */
const POSTGRES_PASSWORD_F = z.string().min(1).optional();

/* ── Flat Env schema: core required, contextual groups optional ── */

export const envSchema = z.object({
  NODE_ENV: NODE_ENV_F,
  LOG_LEVEL: LOG_LEVEL_F,
  DATABASE_URL: DATABASE_URL_F,
  REDIS_URL: REDIS_URL_F,
  HTTP_PORT: HTTP_PORT_F,
  EXECUTION_RELAY_BIND: EXECUTION_RELAY_BIND_F,
  EXECUTION_RELAY_URL: EXECUTION_RELAY_URL_F,

  VAULT_KEK_BASE64: VAULT_KEK_BASE64_F.optional(),
  VAULT_KEK_ID: VAULT_KEK_ID_F,
  VAULT_DEK_ROTATION_DAYS: VAULT_DEK_ROTATION_DAYS_F,
  VAULT_TOKEN_REFRESH_GUARD_WINDOW_MIN: VAULT_TOKEN_REFRESH_GUARD_WINDOW_MIN_F,

  PARQUET_ARCHIVE_PATH: PARQUET_ARCHIVE_PATH_F,
  PARQUET_DISK_ALERT_PCT: PARQUET_DISK_ALERT_PCT_F,
  TIMESCALE_HOT_WINDOW_DAYS: TIMESCALE_HOT_WINDOW_DAYS_F,
  QUOTE_PROXY_CACHE_MS: QUOTE_PROXY_CACHE_MS_F,

  GDELT_BASE_URL: GDELT_BASE_URL_F,
  FRED_BASE_URL: FRED_BASE_URL_F,
  FRED_API_KEY: FRED_API_KEY_F,

  AI_LLM_API_KEY: AI_LLM_API_KEY_F,
  AI_MONTHLY_COST_CAP_USD: AI_MONTHLY_COST_CAP_USD_F,

  MONITOR_EMBED_URL: MONITOR_EMBED_URL_F,
  MONITOR_REDIS_PASSWORD: MONITOR_REDIS_PASSWORD_F.optional(),
  MONITOR_REDIS_TOKEN: MONITOR_REDIS_TOKEN_F.optional(),
  WM_SESSION_SECRET: WM_SESSION_SECRET_F.optional(),
  RELAY_SHARED_SECRET: RELAY_SHARED_SECRET_F.optional(),

  FEATURE_CTRADER_ENABLED: FEATURE_CTRADER_ENABLED_F,
  FEATURE_DXTRADE_ENABLED: FEATURE_DXTRADE_ENABLED_F,
  DEMAND_GATE_ATTEMPT_THRESHOLD: DEMAND_GATE_ATTEMPT_THRESHOLD_F,
  DEMAND_GATE_WINDOW_DAYS: DEMAND_GATE_WINDOW_DAYS_F,
  DEMAND_GATE_FUNDED_PARTNER_USERS: DEMAND_GATE_FUNDED_PARTNER_USERS_F,

  FEATURE_TELEGRAM_ALERTS: FEATURE_TELEGRAM_ALERTS_F,
  FEATURE_MOBILE_PUSH: FEATURE_MOBILE_PUSH_F,

  FREE_TIER_MAX_LIVE_VENUE_CONNECTIONS: FREE_TIER_MAX_LIVE_VENUE_CONNECTIONS_F,

  DEMO_USER_PASSWORD: DEMO_USER_PASSWORD_F,
  POSTGRES_PASSWORD: POSTGRES_PASSWORD_F,
});

export type Env = z.infer<typeof envSchema>;

/* ── Strict contextual groups (fail fast where the secret is needed) ── */

/** Required by the security vault (Stage 3). */
export const vaultEnvSchema = z.object({
  VAULT_KEK_BASE64: VAULT_KEK_BASE64_F,
  VAULT_KEK_ID: VAULT_KEK_ID_F,
  VAULT_DEK_ROTATION_DAYS: VAULT_DEK_ROTATION_DAYS_F,
  VAULT_TOKEN_REFRESH_GUARD_WINDOW_MIN: VAULT_TOKEN_REFRESH_GUARD_WINDOW_MIN_F,
});

export type VaultEnv = z.infer<typeof vaultEnvSchema>;

/** Required by the WorldMonitor `monitor` compose profile (D52, Stage 4). */
export const monitorEnvSchema = z.object({
  MONITOR_EMBED_URL: MONITOR_EMBED_URL_F,
  MONITOR_REDIS_PASSWORD: MONITOR_REDIS_PASSWORD_F,
  MONITOR_REDIS_TOKEN: MONITOR_REDIS_TOKEN_F,
  WM_SESSION_SECRET: WM_SESSION_SECRET_F,
  RELAY_SHARED_SECRET: RELAY_SHARED_SECRET_F,
});

export type MonitorEnv = z.infer<typeof monitorEnvSchema>;

/* ── Parsing API ── */

export type EnvParseResult =
  | { ok: true; env: Env }
  | { ok: false; issues: string[] };

/** Parse a raw variable record (usually process.env) into a typed Env. */
export function parseEnv(raw: Record<string, string | undefined>): EnvParseResult {
  const filtered: Record<string, string> = {};
  for (const [key, value] of Object.entries(raw)) {
    if (value !== undefined) filtered[key] = value;
  }
  const result = envSchema.safeParse(filtered);
  if (result.success) {
    return { ok: true, env: result.data };
  }
  return {
    ok: false,
    issues: result.error.issues.map((issue) => {
      const path = issue.path.join('.');
      return `${path.length > 0 ? path : '(root)'}: ${issue.message}`;
    }),
  };
}

/** Throwing variant for process bootstrap. */
export function parseEnvOrThrow(raw: Record<string, string | undefined>): Env {
  const result = parseEnv(raw);
  if (!result.ok) {
    throw new Error(`Invalid environment:\n  - ${result.issues.join('\n  - ')}`);
  }
  return result.env;
}
