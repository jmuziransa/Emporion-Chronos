# ADR-0003: WorldMonitor sidecar isolation contract

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** Owner (jmuziransa)

## Context

Emporion Chronos needs situational-awareness monitoring (markets,
commodities, crypto, macro fear/greed). `koala73/worldmonitor` (AGPL-3.0,
v2.11.9) provides this. AGPL-3.0 is viral: linking, copying, or rebranding
its code into the proprietary platform would contaminate the whole tree.
The platform is proprietary, so worldmonitor must be adopted as a strictly
isolated, unmodified sidecar (D52).

## Decision

### Pin & tree

- `monitoring/worldmonitor/` is a **read-only vendored mirror** of
  `jmuziransa/worldmonitor` (itself the mirror of koala73/worldmonitor)
  **v2.11.9 at commit `502a3b8`** (10,850 files, 241 MB).
- The **only** file authored in our repository inside that directory is
  `monitoring/worldmonitor/REPORT.md` (pin record + isolation rules).
- Updates happen **strictly via mirror re-sync** — never local patches.
  `infra/scripts/verify-wm-pin.sh` asserts the pin in CI and in drills.
- No line of worldmonitor code may be copied, imported, or adapted into any
  proprietary package; it is never rebranded, reskinned, or relicensed.

### Runtime isolation

- WorldMonitor runs in its own opt-in Docker Compose **`monitor` profile**
  with **4 containers**: worldmonitor app (nginx static build + Node API
  sidecar, host port **3080**), redis (256 MB LRU), redis-rest (Upstash-
  compatible REST proxy), and relay (seeds market/commodity/crypto quotes
  from keyless public sources — Yahoo Finance chart endpoints, CoinGecko —
  every 15 min).
- **4 required secrets:** `REDIS_PASSWORD`, `REDIS_TOKEN`,
  `WM_SESSION_SECRET`, `RELAY_SHARED_SECRET`.
- RAM budget ~2 GB within the host envelope. Health check `/api/health`
  (seed freshness ≤ 30 min).
- The full variant runs; pointing `/embed` at finance is config only, not a
  fork.

### Integration contract

- The platform embeds it as an **iframe at `/dashboard/monitoring`** via
  `MONITOR_EMBED_URL`; the API gateway exposes a **worldmonitor proxy**
  route that verifies `RELAY_SHARED_SECRET` before bridging to `:3080`.
- **Same-origin quote proxy endpoints** (`list-market-quotes`,
  `list-commodity-quotes`, `list-crypto-quotes`, `get-fear-greed-index`)
  serve the terminal with a **5-minute server-side cache** (far under the
  60 req/min anonymous limit) and **fall back directly to public sources**
  when the sidecar is down.
- When the `monitor` profile is off, the main stack must boot cleanly and
  every monitor-dependent surface must **degrade gracefully** (clean 503
  JSON from the proxy; the panel hides — no dead UI).

## Consequences

- Zero AGPL contamination: the license boundary is a process boundary. The
  proprietary tree contains no worldmonitor-derived code.
- Pin verification (`verify-wm-pin.sh`) makes drift mechanically
  detectable; a mismatch fails CI.
- Monitoring outages cannot affect trading: the sidecar holds no order
  path, and its absence degrades the UI gracefully instead of breaking
  pages (runbook 13 covers the failure mode).
- Upgrades are deliberate re-sync ceremonies (recorded in REPORT.md), not
  silent dependency bumps.
