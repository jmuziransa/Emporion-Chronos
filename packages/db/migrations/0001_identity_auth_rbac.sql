-- 0001 — Identity, auth, RBAC, plans & billing domains (Table 9).
-- Multi-tenant from Day 1 (D13): user-scoped tables carry user_id and are
-- RLS-enforced in 0016. No payments at launch (D22) — the billing tables
-- exist Day 1 per the schema contract but carry no live processor state.

CREATE TABLE users (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email           text NOT NULL UNIQUE,
  -- scrypt:N:r:p:salt-hex:hash-hex (see packages/db/src/seed.ts); never plaintext.
  password_hash   text,
  display_name    text NOT NULL,
  is_active       boolean NOT NULL DEFAULT true,
  mfa_enabled     boolean NOT NULL DEFAULT false,
  -- TOTP secret, vault-encrypted by the app layer before storage (Stage 3/7).
  mfa_secret_enc  bytea,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users (id),
  -- Session token is stored hashed; the raw token only exists in the browser.
  token_hash  text NOT NULL UNIQUE,
  ip          text,
  user_agent  text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz
);
CREATE INDEX sessions_user_id_idx ON sessions (user_id);

CREATE TABLE roles (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name        text NOT NULL UNIQUE,
  description text NOT NULL DEFAULT ''
);

CREATE TABLE user_roles (
  user_id  uuid NOT NULL REFERENCES users (id),
  role_id  uuid NOT NULL REFERENCES roles (id),
  PRIMARY KEY (user_id, role_id)
);

CREATE TABLE plans (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name           text NOT NULL UNIQUE,
  description    text NOT NULL DEFAULT '',
  price_monthly  numeric(12, 2) NOT NULL DEFAULT 0,
  created_at     timestamptz NOT NULL DEFAULT now()
);

-- Free tier hard limit (D12/D48): paper trading unlimited, 1 live-venue
-- connection, all safety surfaces free.
CREATE TABLE plan_limits (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  plan_id      uuid NOT NULL REFERENCES plans (id),
  limit_key    text NOT NULL,
  limit_value  text NOT NULL,
  UNIQUE (plan_id, limit_key)
);

CREATE TABLE subscriptions (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users (id),
  plan_id       uuid NOT NULL REFERENCES plans (id),
  status        text NOT NULL CHECK (status IN ('active', 'trial', 'cancelled', 'expired')),
  period_start  timestamptz NOT NULL,
  period_end    timestamptz NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, plan_id, period_start)
);

CREATE TABLE invoices (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          uuid NOT NULL REFERENCES users (id),
  subscription_id  uuid NOT NULL REFERENCES subscriptions (id),
  amount           numeric(12, 2) NOT NULL CHECK (amount >= 0),
  status           text NOT NULL CHECK (status IN ('draft', 'open', 'paid', 'void', 'uncollectible')),
  issued_at        timestamptz NOT NULL DEFAULT now(),
  due_at           timestamptz,
  paid_at          timestamptz
);

-- Entitlements registry: news vendors, options feeds, FRED keys.
CREATE TABLE entitlements (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users (id),
  feed_key    text NOT NULL,
  granted_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz,
  UNIQUE (user_id, feed_key)
);

CREATE TABLE workspaces (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name            text NOT NULL,
  owner_user_id   uuid NOT NULL REFERENCES users (id),
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE workspace_members (
  workspace_id  uuid NOT NULL REFERENCES workspaces (id),
  user_id       uuid NOT NULL REFERENCES users (id),
  role          text NOT NULL CHECK (role IN ('admin', 'trader', 'viewer')),
  joined_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, user_id)
);
