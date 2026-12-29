# Data Provenance

Source lineage, canonical data contracts, and truth labeling for Emporion
Chronos. This document is normative: every ingestor, writer, archive, and
consumer implemented in this repository must comply with it.

## 1. Source-of-truth model

Four stores, strictly one-way (Tier 4 of the architecture):

```
venues/adapters ──▶ Redis (hot, short-term) ──▶ Postgres (source of record) ──▶ Parquet (immutable cold archive)
                                                        ▲
                        DuckDB (analytics federation) ───┘  (attaches Postgres catalog + native Parquet scans)
```

- **Redis** — hot short-term store; never backed up, never the record. On
  restart it is rebuilt from Postgres (never from zero); bots resume from
  `state()` snapshots. Footprint budget: 2.08 MiB per symbol (1.3× overhead
  included); 200 symbols → 417 MiB (provision 512 MiB); 1,000 symbols →
  2.08 GiB (provision 2.5 GiB); alarm at 80%.
- **Postgres** — the source of record, with monthly RANGE partitioning on
  `fills(filled_at)` and `bars(bar_ts)` from Day 1. Hot window: 90 days;
  older partitions are detached and archived to Parquet — never deleted.
- **Parquet** — immutable cold archive partitioned by
  `symbol / timeframe / year`. Kept forever (D28). Partition checksums are
  verified at write and at every quarterly DR walk. Disk alert at 75%
  triggers the archive-offload runbook (D28b).
- **DuckDB** — federates Postgres + Parquet for analytics; backtests never
  touch Redis; nothing on the hot path blocks on disk.

## 2. Canonical tick grammar (versioned, additive)

Every normalized tick carries:

| Field | Meaning |
| ----- | ------- |
| `instrument` | Canonical instrument identifier |
| `timestamp` | Venue UTC epoch ms **plus** recorded clock offset |
| `receive_ts` | Platform NTP UTC epoch ms |
| `bid`, `ask` | Required on two-sided venues; `null` on last-trade venues |
| `last` | Last-trade price where provided |
| `volume` | Tick volume where provided |
| `source_connection_id` | Which venue connection produced the tick |
| `grammar_version` | Tick grammar version (bump = additive change only) |

**Never store derived values** (`mid`, `spread` are computed, not stored).

## 3. Canonical depth (L2) grammar

A separate ladder (not merged into ticks): `instrument`, `side`, `level`,
`price`, `size`, `sequence`. A sequence gap triggers a **full ladder
resnapshot** — never a guessed merge. Crossed books and stale snapshots are
flagged and non-actionable.

## 4. Clock discipline

- Never sequence events across venues using raw timestamps.
- Within a venue: sequence by venue sequence / venue timestamp.
- Across venues: sequence by leader stream order + follower venue truth.
- Clock skew > 500 ms fails the agent health check; the controller refuses
  commands until NTP resync.

## 5. Truth labels (sticky, five values)

Every displayed value carries exactly one provenance label:
`declared`, `inferred`, `computed`, `simulated`, `emulated`.

- Labels are **never silently upgraded** (an `inferred` value later confirmed
  by a `declared` pull transitions via an audited event).
- Emulated features (OCO / trailing stops on venues lacking native support)
  are displayed with the `emulated` label, distinct from `native`.
- Paper/sim values are always labeled `simulated` — never shown as live.

## 6. News, macro & open-book sources

Free-first at launch (D7 / D23 / D45). Paid providers (Trading Economics,
Finnhub) are adopted only when traffic justifies.

| Source | Contract | Capacity |
| ------ | -------- | -------- |
| GDELT 2.0 events/doc API | lands in the **`gdelt_events`** table (see §6.1) | up to 1,000,000 articles/day (D39) |
| Curated RSS | `news_sources` → `news_events`, per-feed fetch schedule | — |
| FRED | `fred_series` (series observations cached server-side) | — |
| Public records | EDGAR, eFD, House Clerk, USAspending, FINRA, COT, FOMC mirrors with provenance deep links | — |

### 6.1 `gdelt_events` naming contract

The canonical table name is **`gdelt_events`** — the spelling `gdel_events`
seen in legacy material (old Table 9) is a typo and is fixed everywhere in
this repository. Contract: unique per (provider, external event id); indexed
on `event_time` and `tone`; all ingestion idempotent on replay/backfill so
re-running any window never duplicates rows. News monitoring is read-only
(D52): it watches, classifies, alerts, and exposes inputs to strategies and
copy planners — it never holds an order path.

### 6.2 Sentiment policy (D20 / D33)

Tiered: rule/keyword scoring on **all** items; capped external LLM API,
opt-in, on high-impact items only. No local LLM at launch; rules-based
fallback is local.

## 7. Market-data archive provenance

Every stored bar records:

- source connection / backfill run that produced it,
- formation path: `live_rollup` vs `backfilled_merge`,
- revision state,
- partition checksum.

Golden M1 bars are immutable, versioned snapshots; a nightly drift check
diffs the archive against official venue history. Corporate actions carry
dual views (`as_reported` + `adjusted`) with stored adjustment events.

## 8. Data quality rules (enforced upstream of Redis)

- Gap detection runs against the venue calendar; a gap is **flagged** and
  scheduled for backfill — never silently interpolated.
- Bad ticks (beyond 10× the 60 s median size or > 5% price deviation from
  the last good tick, per-venue overridable) are **quarantined, not
  dropped**.
- Cross-venue sanity: flag both feeds if multi-venue prices disagree > 1%.
- Instrument quality state machine:
  `LIVE → DEGRADED → HALTED → RECOVERING` with quarantined data excluded
  from screeners/copy/backtests until evidence-based recovery (N clean
  ticks + reconciliation pass).

## 9. Never-synthesize rule

The platform never fabricates DOM ladders, tapes, or footprints when a venue
does not provide them. Unsupported order features are disabled with an inline
reason ("disable-and-say-why"), never approximated.
