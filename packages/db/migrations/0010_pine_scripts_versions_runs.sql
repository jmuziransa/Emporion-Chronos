-- 0010 — Pine scripts, immutable versions with a first-class version graph,
-- settings presets, compile/run history (§53.4, §51, D4).
--
-- One editor, no version banner: language_version is read from
-- //@version=5 or //@version=6 in the immutable source (v6 experimental).

CREATE TABLE scripts (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             uuid NOT NULL REFERENCES users (id),
  name                text NOT NULL,
  kind                text NOT NULL CHECK (kind IN ('indicator', 'strategy')),
  current_version_id  uuid,
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now()
);
-- FK added after script_versions exists (circular reference).
ALTER TABLE scripts DROP CONSTRAINT IF EXISTS scripts_current_version_fk;
-- (constraint created below)

CREATE TABLE script_versions (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  script_id        uuid NOT NULL REFERENCES scripts (id),
  -- Denormalized owner for RLS (multi-tenant from Day 1, D13).
  user_id          uuid NOT NULL REFERENCES users (id),
  version          integer NOT NULL CHECK (version >= 1),
  -- Immutable source. language_version: 5 or 6 (v6 = experimental, D4).
  source           text NOT NULL,
  language_version integer NOT NULL CHECK (language_version IN (5, 6)),
  -- One input schema drives four consumers (§51.4).
  input_schema     jsonb NOT NULL DEFAULT '[]'::jsonb,
  changelog        text NOT NULL DEFAULT '',
  created_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (script_id, version)
);

ALTER TABLE scripts
  ADD CONSTRAINT scripts_current_version_fk FOREIGN KEY (current_version_id) REFERENCES script_versions (id);

-- Version-graph edges: edit, convert, fork, merge (§53.4).
CREATE TABLE script_version_edges (
  from_version_id  uuid NOT NULL REFERENCES script_versions (id),
  to_version_id    uuid NOT NULL REFERENCES script_versions (id),
  edge_type        text NOT NULL CHECK (edge_type IN ('edit', 'convert', 'fork', 'merge')),
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (from_version_id, to_version_id, edge_type)
);

CREATE TABLE settings_presets (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  script_version_id uuid NOT NULL REFERENCES script_versions (id),
  user_id          uuid NOT NULL REFERENCES users (id),
  name             text NOT NULL,
  instrument_id    uuid REFERENCES instruments (id),
  params           jsonb NOT NULL DEFAULT '{}'::jsonb,
  UNIQUE (script_version_id, user_id, name)
);

-- Compile/run history: diagnostics (incl. v6-experimental tags), status.
CREATE TABLE pine_runs (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  script_version_id uuid NOT NULL REFERENCES script_versions (id),
  requested_by      uuid NOT NULL REFERENCES users (id),
  status           text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
  diagnostics      jsonb,
  error            text,
  started_at       timestamptz,
  finished_at      timestamptz
);
CREATE INDEX pine_runs_requested_idx ON pine_runs (requested_by);
