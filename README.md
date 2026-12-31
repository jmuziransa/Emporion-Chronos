# Emporion Chronos

Multi-asset trading platform: manual terminal, Pine strategy engine (v5 +
experimental v6), honest backtesting (WFO / Monte Carlo / info-only dossiers),
copy engine v2, and a 7-rail execution relay that is the **sole** order path to
every venue — plus the AGPL-quarantined WorldMonitor sidecar for situational
awareness.

This repository is a **greenfield rebuild**: all pre-existing code lives on the
`backup` branch and is strictly off-limits. Everything on `main` is built fresh,
stage by stage, with zero stubs and zero placeholders.

## Status

Built stage by stage (18 stages, hard stop between each):

| Stage | Phase | Deliverable | State |
| ----- | ----- | ----------- | ----- |
| 0 | P0 | Repo reset, `backup` branch, governance skeleton, CI | ✅ |
| 1 | P0 | Shared types, Zod config, SLA constants | ✅ |
| 2 | P0 | ~60-table Postgres/Timescale schema + seeds | ✅ |
| 3 | P0 | Security vault, envelope encryption, key rotation | ⬚ |
| 4 | P0.5 | WorldMonitor sidecar isolation contract | ⬚ |
| 5 | P0.5 | Data plane, DQ gate, news ingest, permanent Parquet | ⬚ |
| 6 | P0.5 | 7-rail execution relay, kill switches, reconciler | ⬚ |
| 7 | P0.5 | API gateway, auth/MFA/RBAC, quote proxy, WS hub | ⬚ |
| 8 | P1 | Adapter contract + OANDA / Alpaca / Paper-Sim | ⬚ |
| 9 | P1 | Pine engine (v5/v6) + Web Worker boundary | ⬚ |
| 10 | P1 | Honest backtester, WFO, Monte Carlo, risk score | ⬚ |
| 11 | P1 | Notifications, quiet hours, escalation, webhooks | ⬚ |
| 12 | P1 | Web terminal, single Pine editor (MLP exit gate) | ⬚ |
| 13 | P2/2b | Prop/CFD venue family, multi-asset expansion | ⬚ |
| 14 | P2 | Copy engine v2 + MT5 fleet bridge | ⬚ |
| 15 | P2 | Converters, no-code, AI assistant, analysis, portfolio | ⬚ |
| 16 | P3 | Firecracker microVM + render-only WASM SDK | ⬚ |
| 17 | P3 | Rust HFT lane, observability, DR drill, launch gate | ⬚ |

## Layout

```
apps/           Web terminal & studio UI (React + TypeScript)
packages/       shared-types, shared-config, db (migrations/seeds/client)
services/       api-gateway, security-vault, data-ingest, execution-relay,
                venue-adapters, copy-engine, pine-engine, backtest-engine,
                notifications, mcp-server, sandbox-runner, hft-lane-rust
infra/           docker compose profiles, scripts, terraform, observability
monitoring/     worldmonitor — READ-ONLY AGPL mirror (see its REPORT.md)
docs/           architecture (ADRs), governance, api, runbooks
```

## Development

Requires Node >= 22 and pnpm (version pinned in `package.json`).

```bash
pnpm install        # install workspace dependencies
pnpm lint           # ESLint across the monorepo
pnpm typecheck      # tsc --noEmit via turbo (per package)
pnpm test           # unit + integration tests via turbo
pnpm build          # build all packages via turbo
pnpm license-check  # dependency license gate (infra/scripts/check-licenses.mjs)
pnpm db:migrate     # apply packages/db/migrations (idempotent; Timescale when available)
pnpm db:seed        # venues + FX/CFD instruments + worked demo fixtures (idempotent)
```

Tests need a live Postgres at `DATABASE_URL` (CI provides a
`timescale/timescaledb` service; locally see `infra/docker/docker-compose.yml`
— the migrations take the hypertable path with Timescale and a partitioned
fallback otherwise, both implemented and covered by tests).

## Governance

- [docs/governance/OSS_LICENSE_INVENTORY.csv](docs/governance/OSS_LICENSE_INVENTORY.csv) —
  allowed / quarantined / excluded third-party code. Enforced in CI.
- [docs/governance/DATA_PROVENANCE.md](docs/governance/DATA_PROVENANCE.md) —
  data-source lineage and the `gdelt_events` schema contract.
- [docs/governance/DECISIONS_LOG.md](docs/governance/DECISIONS_LOG.md) —
  binding decisions D1–D52, mirrored for repo-local PR citations.
- [docs/architecture/](docs/architecture/) — ADRs 0001–0005.

## Hard invariants (every commit)

1. **One rail for every surface** — every order intent, from any client, goes
   through the execution relay's 7 fixed rails. No component calls a venue
   order endpoint directly.
2. **Zero plaintext secrets** in code or logs; zero browser-side venue
   credentials; per-account DEKs sealed by a boot-env KEK.
3. **`monitoring/worldmonitor/` is read-only** — pinned mirror of
   `jmuziransa/worldmonitor` commit `502a3b8` (AGPL-3.0). Only
   `monitoring/worldmonitor/REPORT.md` may be authored here; updates happen
   strictly via mirror re-sync.
4. **No AGPL/GPL contamination** — no code copied from worldmonitor or the
   excluded libraries (`vectorbt`, `backtesting.py`, `pandas-ta`, `hikyuu`).
5. **Zero stubs, zero `TODO`s, zero `pass`/`NotImplementedError` placeholders.**
6. **The `backup` branch is off-limits** — never checked out, read, diffed,
   copied, or referenced.

This repository is not investment advice, a brokerage service, or a
solicitation. The venues hold the money; the user trades; the platform serves.
