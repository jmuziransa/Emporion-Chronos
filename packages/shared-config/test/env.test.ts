import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
  envSchema,
  monitorEnvSchema,
  parseEnv,
  parseEnvOrThrow,
  vaultEnvSchema,
} from '../src/index.js';

/** A KEK generated with `openssl rand -base64 32` (43 chars + '='). */
const VALID_KEK = 'kKcS1eYF9XQ7hKm2ZbQ6u3nWpR8vT4yJ1oD5gH0lA7s=';

const baseEnv: Record<string, string> = {
  NODE_ENV: 'development',
  DATABASE_URL: 'postgresql://emporion:secret@localhost:5432/emporion',
  REDIS_URL: 'redis://localhost:6379',
};

describe('parseEnv', () => {
  it('parses a minimal valid environment with defaults', () => {
    const result = parseEnv(baseEnv);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.env.LOG_LEVEL).toBe('info');
    expect(result.env.HTTP_PORT).toBe(8080);
    expect(result.env.EXECUTION_RELAY_BIND).toBe('127.0.0.1:7788');
    expect(result.env.VAULT_KEK_BASE64).toBeUndefined();
    expect(result.env.QUOTE_PROXY_CACHE_MS).toBe(300_000);
    expect(result.env.FREE_TIER_MAX_LIVE_VENUE_CONNECTIONS).toBe(1);
  });

  it('coerces numeric and boolean variables', () => {
    const result = parseEnv({
      ...baseEnv,
      HTTP_PORT: '9090',
      PARQUET_DISK_ALERT_PCT: '75',
      FEATURE_TELEGRAM_ALERTS: 'true',
    });
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.env.HTTP_PORT).toBe(9090);
    expect(result.env.PARQUET_DISK_ALERT_PCT).toBe(75);
    expect(result.env.FEATURE_TELEGRAM_ALERTS).toBe(true);
  });

  it('rejects a missing required DATABASE_URL with the key named', () => {
    const result = parseEnv({ REDIS_URL: 'redis://localhost:6379' });
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.issues.some((i) => i.includes('DATABASE_URL'))).toBe(true);
  });

  it('rejects a missing REDIS_URL with the key named', () => {
    const result = parseEnv({ DATABASE_URL: 'postgresql://x' });
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.issues.some((i) => i.includes('REDIS_URL'))).toBe(true);
  });

  it('rejects an out-of-range port', () => {
    const result = parseEnv({ ...baseEnv, HTTP_PORT: '99999' });
    expect(result.ok).toBe(false);
  });

  it('rejects a malformed execution relay URL', () => {
    const result = parseEnv({ ...baseEnv, EXECUTION_RELAY_URL: 'not-a-url' });
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.issues.some((i) => i.includes('EXECUTION_RELAY_URL'))).toBe(true);
  });

  it('rejects a non-boolean flag value', () => {
    const result = parseEnv({ ...baseEnv, FEATURE_MOBILE_PUSH: 'yes' });
    expect(result.ok).toBe(false);
  });

  it('accepts a valid 32-byte base64 KEK and rejects weak ones', () => {
    expect(parseEnv({ ...baseEnv, VAULT_KEK_BASE64: VALID_KEK }).ok).toBe(true);
    const tooShort = parseEnv({ ...baseEnv, VAULT_KEK_BASE64: 'c2hvcnQ=' });
    expect(tooShort.ok).toBe(false);
    if (tooShort.ok) return;
    expect(tooShort.issues.some((i) => i.includes('VAULT_KEK_BASE64'))).toBe(true);
  });

  it('parseEnvOrThrow throws with every issue listed', () => {
    expect(() => parseEnvOrThrow({})).toThrow(/DATABASE_URL/);
    expect(() => parseEnvOrThrow({})).toThrow(/REDIS_URL/);
  });
});

describe('strict contextual groups', () => {
  it('vaultEnvSchema requires the KEK', () => {
    expect(vaultEnvSchema.safeParse({}).success).toBe(false);
    const ok = vaultEnvSchema.safeParse({ VAULT_KEK_BASE64: VALID_KEK });
    expect(ok.success).toBe(true);
    if (ok.success) {
      expect(ok.data.VAULT_DEK_ROTATION_DAYS).toBe(90);
    }
  });

  it('monitorEnvSchema requires all four secrets plus the embed URL (D52)', () => {
    expect(monitorEnvSchema.safeParse({}).success).toBe(false);
    const missingOne = monitorEnvSchema.safeParse({
      MONITOR_EMBED_URL: 'http://localhost:3080',
      MONITOR_REDIS_PASSWORD: 'x',
      MONITOR_REDIS_TOKEN: 'x',
      WM_SESSION_SECRET: 'x',
      // RELAY_SHARED_SECRET missing
    });
    expect(missingOne.success).toBe(false);
    const full = monitorEnvSchema.safeParse({
      MONITOR_EMBED_URL: 'http://localhost:3080',
      MONITOR_REDIS_PASSWORD: 'x',
      MONITOR_REDIS_TOKEN: 'x',
      WM_SESSION_SECRET: 'x',
      RELAY_SHARED_SECRET: 'x',
    });
    expect(full.success).toBe(true);
  });
});

describe('env mirrors .env.example', () => {
  it('covers every variable declared in .env.example', () => {
    const envExample = readFileSync(new URL('../../../.env.example', import.meta.url), 'utf8');
    const declared = [...envExample.matchAll(/^([A-Z][A-Z0-9_]*)=/gm)].flatMap((m) =>
      m[1] === undefined ? [] : [m[1]],
    );
    expect(declared.length).toBeGreaterThan(20);
    // Compare against the schema's known keys (absent optionals are omitted
    // from a parse output, so a parsed object is the wrong oracle).
    const schemaKeys = Object.keys(envSchema.shape);
    for (const key of declared) {
      expect(schemaKeys, `.env.example key ${key} must exist in envSchema`).toContain(key);
    }
    // Sanity: the schema parses with every declared variable present.
    parseEnvOrThrow({
      ...baseEnv,
      VAULT_KEK_BASE64: VALID_KEK,
      MONITOR_REDIS_PASSWORD: 'x',
      MONITOR_REDIS_TOKEN: 'x',
      WM_SESSION_SECRET: 'x',
      RELAY_SHARED_SECRET: 'x',
      POSTGRES_PASSWORD: 'x',
      FRED_API_KEY: 'k',
      AI_LLM_API_KEY: 'k',
    });
  });
});
