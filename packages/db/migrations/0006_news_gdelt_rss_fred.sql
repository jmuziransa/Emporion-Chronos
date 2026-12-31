-- 0006 — News, GDELT (gdelt_events — Table 9 typo fixed), RSS, FRED,
-- economic calendar (§16.3, D7/D23/D39/D45, DATA_PROVENANCE §6).
--
-- News monitoring is read-only (D52): it watches, classifies, alerts, and
-- exposes inputs to strategies/copy planners — no order path. Free-first:
-- GDELT + curated RSS + FRED at launch; paid providers when traffic
-- justifies. Capacity: up to 1M articles/day (D39).

CREATE TABLE news_sources (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind            text NOT NULL CHECK (kind IN ('rss', 'gdelt', 'fred')),
  name            text NOT NULL,
  url             text NOT NULL DEFAULT '',
  enabled         boolean NOT NULL DEFAULT true,
  -- Fetch schedule (cron expression, 5 fields, host clock).
  fetch_schedule  text NOT NULL DEFAULT '',
  last_fetch_at   timestamptz,
  UNIQUE (kind, name)
);

CREATE TABLE news_events (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id     uuid NOT NULL REFERENCES news_sources (id),
  external_id   text NOT NULL,
  title         text NOT NULL,
  url           text,
  published_at  timestamptz NOT NULL,
  summary       text NOT NULL DEFAULT '',
  raw           jsonb,
  UNIQUE (source_id, external_id)
);
CREATE INDEX news_events_published_idx ON news_events (published_at DESC);

-- CANONICAL TABLE NAME: gdelt_events. The legacy spelling "gdel_events"
-- (old Table 9) is a typo and must not appear anywhere in this repository.
-- Ingestion is idempotent on (provider, external_id) so replaying any
-- window never duplicates rows; event_time and tone are indexed (§4.2).
CREATE TABLE gdelt_events (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  provider        text NOT NULL DEFAULT 'gdelt',
  external_id     text NOT NULL,
  event_time      timestamptz NOT NULL,
  tone            numeric(8, 4),
  title           text NOT NULL,
  url             text,
  source_domain   text,
  language        text,
  raw             jsonb,
  ingested_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (provider, external_id)
);
CREATE INDEX gdelt_events_event_time_idx ON gdelt_events (event_time DESC);
CREATE INDEX gdelt_events_tone_idx ON gdelt_events (tone);

CREATE TABLE fred_series (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  series_id        text NOT NULL UNIQUE,
  title            text NOT NULL,
  frequency         text NOT NULL DEFAULT '',
  updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE fred_observations (
  series_id  uuid NOT NULL REFERENCES fred_series (id),
  obs_ts     date NOT NULL,
  value      numeric(24, 8),
  PRIMARY KEY (series_id, obs_ts)
);

-- Economic calendar: unique per provider+external id; the third free source
-- after RSS + GDELT so the calendar degrades to free sources before going
-- dark (D7). Anti-lookahead in replay is enforced by consumers.
CREATE TABLE economic_events (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  provider     text NOT NULL,
  external_id  text NOT NULL,
  event_time   timestamptz NOT NULL,
  country      text NOT NULL DEFAULT '',
  title        text NOT NULL,
  impact       text NOT NULL CHECK (impact IN ('high', 'medium', 'low', 'none')) DEFAULT 'none',
  actual       text,
  forecast     text,
  prior        text,
  UNIQUE (provider, external_id)
);
CREATE INDEX economic_events_time_idx ON economic_events (event_time DESC);
