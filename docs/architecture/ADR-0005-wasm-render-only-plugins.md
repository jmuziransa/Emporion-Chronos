# ADR-0005: Render-only WASM plugin SDK

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** Owner (jmuziransa)

## Context

The platform needs a plugin system so users and third parties can extend the
terminal with custom panels and visualizations. Plugins are untrusted code
running close to a trading application — the historical failure mode is a
plugin runtime that quietly grows execution capability (placing orders,
reading accounts) and becomes an attack surface on the money path. Earlier
drafts considered sandboxed JS iframes (§40.3); D29 selects WASM with a
render-only ABI instead.

## Decision

The plugin runtime is a **WASM host** exposing a strictly **render-only ABI**:

- **Capabilities:** a plugin may declare **panel slots** (where it renders)
  and **read-data needs** (which market/indicator series it may read). That
  is the entire ABI surface.
- **Zero order shapes:** the ABI contains no order-creation, order-modify,
  account, credential, relay, or network host functions — verified
  mechanically in CI (static import scan of the host surface + runtime test
  asserting every host call from a probe plugin).
- **Frame-time cap:** plugins render under a frame-time budget; a plugin
  that exceeds it is suspended, not throttled-to-death.
- **Language-agnostic:** anything that compiles to WASM works; the SDK
  stays out of the business of vetting source languages.
- **Registry & review:** plugins ship manifests reviewed against the ABI
  before entering the registry; the manifest declares panel slots + data
  needs and nothing more.

The `plugins.ts` shared-types module is the typed ABI definition and must
never expose order-creation shapes (tested explicitly in Stage 1).

## Consequences

- A malicious plugin can, at worst, draw something ugly or get itself
  suspended — it cannot trade, read credentials, or mutate state.
- The ABI is a deny-by-default host surface: new host functions require an
  ADR-level change, not a merge.
- Because the ABI is typed and shared (`packages/shared-types/plugins.ts`),
  front-end, host, and CI agree on one definition, and "zero order shapes"
  is a testable property rather than a convention.
