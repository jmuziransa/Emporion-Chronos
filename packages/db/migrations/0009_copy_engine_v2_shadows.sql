-- 0009 — Copy Engine v2 (§49.1–49.13): groups, members, immutable legs,
-- planner filters/risk rails, baselines, netted shadows, append-only
-- group events, deferred-intent queue.
--
-- Launch scope is same-broker (D19/D44/D46): ≤150 ms P95 at up to 50
-- followers/leader. copy_legs are group-immutable: leaving closes the leg;
-- no re-parenting (§49.12). Never auto-resync/rebase/replay unknown
-- in-flight intents on crash recovery (§46.8) — WAL replay lands in
-- copy_events and an operator confirms.

CREATE TABLE copy_groups (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name                text NOT NULL,
  leader_user_id      uuid NOT NULL REFERENCES users (id),
  leader_account_id   uuid NOT NULL REFERENCES venue_accounts (id),
  state               text NOT NULL DEFAULT 'forming' CHECK (state IN (
    'forming', 'active', 'paused', 'diverged', 'resyncing', 'halted', 'stopped', 'closed')),
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX copy_groups_leader_idx ON copy_groups (leader_user_id);

-- One connection serves many groups: composite PK (group, follower).
CREATE TABLE copy_group_members (
  copy_group_id        uuid NOT NULL REFERENCES copy_groups (id),
  follower_account_id  uuid NOT NULL REFERENCES venue_accounts (id),
  role                 text NOT NULL CHECK (role IN ('source', 'follower')),
  joined_at            timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (copy_group_id, follower_account_id)
);

-- Immutable per-group leg: leaving closes the leg, never re-parents.
CREATE TABLE copy_legs (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  copy_group_id       uuid NOT NULL REFERENCES copy_groups (id),
  follower_account_id uuid NOT NULL REFERENCES venue_accounts (id),
  state               text NOT NULL DEFAULT 'active' CHECK (state IN ('active', 'halted', 'closed')),
  created_at          timestamptz NOT NULL DEFAULT now(),
  closed_at           timestamptz,
  UNIQUE (copy_group_id, follower_account_id)
);

-- Planner filters + sizing + Table 7 risk rails, per leg (§8.1–8.4, §7.2).
-- Direction 'inverse' requires explicit confirmation showing the worked
-- implication ("leader buys → you sell") before activation (§49.13).
CREATE TABLE copy_rules (
  leg_id               uuid PRIMARY KEY REFERENCES copy_legs (id),
  direction            text NOT NULL DEFAULT 'same' CHECK (direction IN ('same', 'inverse')),
  symbol_filter        jsonb NOT NULL,
  magic_filter         jsonb,
  comment_filter       jsonb,
  only_leader_session  boolean NOT NULL DEFAULT true,
  -- Lot refiner (min/max clamp) + execution delay (uniform(min,max) ms).
  lot_refiner          jsonb NOT NULL,
  execution_delay      jsonb NOT NULL,
  sizing               jsonb NOT NULL,
  risk_rails           jsonb NOT NULL
);

-- Reconstructible baseline cache anchored at leg creation (§49.12).
CREATE TABLE leg_baselines (
  leg_id         uuid NOT NULL REFERENCES copy_legs (id),
  instrument_id  uuid NOT NULL REFERENCES instruments (id),
  baseline_net   numeric(20, 6) NOT NULL,
  anchored_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (leg_id, instrument_id)
);

-- Netted shadow per leg+instrument: hedging leader → netting follower
-- keeps target/actual/pending nets (§46.5). Divergence is computed against
-- this shadow and displayed itemized — display-not-punish (§46.6).
CREATE TABLE netted_shadows (
  leg_id         uuid NOT NULL REFERENCES copy_legs (id),
  instrument_id  uuid NOT NULL REFERENCES instruments (id),
  target_net     numeric(20, 6) NOT NULL DEFAULT 0,
  actual_net     numeric(20, 6) NOT NULL DEFAULT 0,
  pending        numeric(20, 6) NOT NULL DEFAULT 0,
  updated_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (leg_id, instrument_id)
);

-- Append-only audit stream for the whole group (grants in 0016: INSERT/SELECT).
CREATE TABLE copy_events (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  copy_group_id   uuid NOT NULL REFERENCES copy_groups (id),
  ts              timestamptz NOT NULL DEFAULT now(),
  kind            text NOT NULL,
  payload         jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX copy_events_group_idx ON copy_events (copy_group_id, ts DESC);

-- Deferred-intent queue shared with the news filter: delay_until =
-- now + uniform(min, max) (§8.4). leg_id NULL for non-copy deferrals.
CREATE TABLE deferred_intents (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  leg_id       uuid REFERENCES copy_legs (id),
  intent       jsonb NOT NULL,
  delay_until  timestamptz NOT NULL,
  executed_at  timestamptz,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX deferred_intents_due_idx ON deferred_intents (delay_until) WHERE executed_at IS NULL;
