-- 0015 — API keys, webhooks & signed deliveries, MCP grants & the human
-- confirmation queue, render-only WASM plugin registry (§29, §59, §60,
-- D29, ADR-0005).
--
-- Public API: URI-versioned /v1, max 2 live versions, 2 quarters
-- deprecation notice — api_version tracks which contract a key targets.

CREATE TABLE api_keys (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      uuid NOT NULL REFERENCES users (id),
  name         text NOT NULL,
  -- Raw key shown once; only the hash is persisted.
  key_hash     text NOT NULL UNIQUE,
  scopes       text[] NOT NULL,
  api_version  integer NOT NULL DEFAULT 1 CHECK (api_version >= 1),
  created_at   timestamptz NOT NULL DEFAULT now(),
  last_used_at timestamptz,
  expires_at   timestamptz,
  revoked_at   timestamptz
);
CREATE INDEX api_keys_user_idx ON api_keys (user_id);

CREATE TABLE webhooks (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users (id),
  url           text NOT NULL,
  -- HMAC-SHA256 signing secret, vault-encrypted by the app before storage.
  signing_secret_enc bytea NOT NULL,
  events        text[] NOT NULL,
  enabled       boolean NOT NULL DEFAULT true,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- Fixed retry ladder 1m/10m/1h/6h then disable with owner notification
-- (§60.5); dispatcher honors it (Stage 11). Delivery ≤ 5s p99.
CREATE TABLE webhook_deliveries (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  webhook_id    uuid NOT NULL REFERENCES webhooks (id),
  event_type    text NOT NULL,
  payload       jsonb NOT NULL,
  attempt       integer NOT NULL DEFAULT 0,
  scheduled_for timestamptz NOT NULL,
  sent_at       timestamptz,
  status        text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'delivered', 'failed', 'disabled')),
  response_code integer,
  response_body text,
  next_retry_at timestamptz,
  last_error    text
);
CREATE INDEX webhook_deliveries_due_idx ON webhook_deliveries (scheduled_for) WHERE status = 'pending';

-- MCP grant taxonomy (§59.3): read grants (market_data, journal_record,
-- open_book, news_layer) and propose grants (propose_orders,
-- propose_strategy_edits, propose_watchlist_alerts). NEVER grantable:
-- credentials, live-permission ceremonies, rail settings, other users'
-- data — the mcp-server (Stage 15) refuses these scope values outright.
CREATE TABLE mcp_grants (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users (id),
  agent_name  text NOT NULL,
  grant_type  text NOT NULL CHECK (grant_type IN ('read', 'propose')),
  scope       text NOT NULL CHECK (scope IN (
    'market_data', 'journal_record', 'open_book', 'news_layer',
    'propose_orders', 'propose_strategy_edits', 'propose_watchlist_alerts')),
  resource    text NOT NULL DEFAULT '',
  granted_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz,
  revoked_at timestamptz
);
CREATE INDEX mcp_grants_user_idx ON mcp_grants (user_id, grant_type, scope);

-- Order proposals stop at the human confirmation queue (§59.2/§59.3):
-- an agent proposal is never auto-applied, never auto-traded.
CREATE TABLE agent_proposals (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users (id),
  grant_id    uuid NOT NULL REFERENCES mcp_grants (id),
  proposal    jsonb NOT NULL,
  status      text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'dismissed', 'expired')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  decided_at  timestamptz
);
CREATE INDEX agent_proposals_pending_idx ON agent_proposals (user_id, created_at) WHERE status = 'pending';

-- Render-only WASM plugin registry (D29, ADR-0005): manifests declare
-- panel slots + read data needs and nothing more — reviewed before
-- approval; the ABI has zero order shapes.
CREATE TABLE wasm_plugins (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  publisher_user_id uuid NOT NULL REFERENCES users (id),
  name              text NOT NULL,
  version           text NOT NULL,
  manifest          jsonb NOT NULL,
  wasm_sha256        text NOT NULL,
  status            text NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'approved', 'rejected', 'suspended')),
  submitted_at      timestamptz NOT NULL DEFAULT now(),
  reviewed_at       timestamptz,
  review_notes      text,
  UNIQUE (name, version)
);
