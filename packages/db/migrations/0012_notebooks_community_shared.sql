-- 0012 — Notebooks, published script listings, ideas with structured
-- outcomes, competitions (§36.6, §53.5, §37, D5, D11).
--
-- Notebooks run in Firecracker microVMs with read-only DuckDB/Parquet +
-- API read models; zero relay/vault access (ADR-0004). Idea feed ranking
-- (§37.7, D11): newcomers rank on paper-trading certificate; no boost/slot.

CREATE TABLE notebooks (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users (id),
  title       text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notebook_snapshots (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  notebook_id  uuid NOT NULL REFERENCES notebooks (id),
  cells        jsonb NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now()
);

-- Published, shareable script listings (community surface).
CREATE TABLE script_listings (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  script_version_id uuid NOT NULL UNIQUE REFERENCES script_versions (id),
  author_user_id   uuid NOT NULL REFERENCES users (id),
  title            text NOT NULL,
  description      text NOT NULL DEFAULT '',
  downloads        integer NOT NULL DEFAULT 0,
  moderated        boolean NOT NULL DEFAULT false,
  published_at     timestamptz NOT NULL DEFAULT now()
);

-- Ideas with platform-scored structured outcomes: hit / stopped / open.
CREATE TABLE ideas (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        uuid NOT NULL REFERENCES users (id),
  instrument_id  uuid REFERENCES instruments (id),
  title          text NOT NULL,
  body           text NOT NULL DEFAULT '',
  outcome        text NOT NULL DEFAULT 'open' CHECK (outcome IN ('open', 'hit', 'stopped')),
  published_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ideas_published_idx ON ideas (published_at DESC);

-- Weekly paper competitions (Phase 3 growth surface; schema Day 1).
CREATE TABLE competitions (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name       text NOT NULL,
  starts_at  timestamptz NOT NULL,
  ends_at    timestamptz NOT NULL,
  rules      jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_at > starts_at)
);

CREATE TABLE competition_entries (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  competition_id    uuid NOT NULL REFERENCES competitions (id),
  user_id           uuid NOT NULL REFERENCES users (id),
  venue_account_id  uuid NOT NULL REFERENCES venue_accounts (id),
  metrics           jsonb NOT NULL DEFAULT '{}'::jsonb,
  submitted_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (competition_id, user_id)
);
