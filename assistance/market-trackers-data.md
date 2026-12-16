# market-trackers-data — the CC0 public-record dumps

> Upstream: LuxAlgo/market-trackers-data (CC0 1.0). Daily dumps of the 18
> public-record datasets pipelined by `market-trackers/`: EDGAR, Senate eFD,
> House Clerk, USAspending, FINRA, COT, FOMC communications, and friends.
> JSON daily deltas, `latest.json`, Parquet siblings, RSS, and a manifest —
> no keys, no accounts, one URL per file.

**Why this tree is not vendored into git (decision B2, `docs/decisions.md`):**
the dumps are ~865 MB of data that upstream regenerates daily. The Plan's
vendoring policy (§47.2) distinguishes living data (installed/pulled, pinned
by manifest) from stable code (vendored); the open-book mirror consumes
these files by fetching them, exactly the way the plan's Table 14 row says:
"CC0 dumps from market-trackers-data (daily), backfilled from the repo's dump
archive. Free, public domain; the mirror re-syncs idempotently."

## Fetch pattern

Each dataset exposes a stable, keyless URL shape (hosted by the upstream
project); the platform's open-book mirror (`backend/app/news/`) re-syncs on
a schedule and records per-row provenance (§16.2):

```text
<base>/datasets/<dataset>/<table>/latest.json      # current full snapshot (manifest)
<base>/datasets/<dataset>/<table>/<YYYY>/<YYYY-MM-DD>.json   # daily delta
<base>/datasets/<dataset>/<table>/parquet/...     # Parquet siblings
```

The sync is idempotent: each row carries its upstream id; re-fetching a day
overwrites nothing (append-only with provenance), and `latest.json` is the
checksum baseline the daily job diffs against.

## Local clone

A full clone was pulled during the build (not committed). To re-pull:

```bash
git clone https://github.com/LuxAlgo/market-trackers-data.git assistance/market-trackers-data
```
