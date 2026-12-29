# ADR-0004: Firecracker microVM sandbox for bots & notebooks

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** Owner (jmuziransa)

## Context

Emporion Chronos runs third-party and user-authored code: bot strategies in
multiple languages (Python/MQL/Rust/Go/Node), research notebook kernels, and
converted/imported strategies. This code is untrusted: it must never be able
to reach the network freely, read platform secrets, exhaust the host, or
persist across runs. Earlier drafts considered gVisor and seccomp profiles;
D5 selects Firecracker instead.

## Decision

Every bot run and notebook kernel executes inside its own **Firecracker
microVM**:

- **Isolation:** one microVM per run — **no shared filesystem**, no shared
  kernel process space, no access to host mounts or platform secrets
  (zero relay/vault access for notebooks; read-only DuckDB/Parquet + API
  read models only).
- **Startup budget:** ~**125 ms** cold start for pre-warmed microVMs from
  the pool manager (notebook kernels: ≤ 3 s cold start, D5).
- **Resource ceilings:** hard CPU, RAM, and wall-clock time caps enforced by
  the executor; violations kill the VM, never leak into the host.
- **Egress:** default-**deny** network. Only an explicit, versioned
  allowlist (`infra/firecracker/egress-allowlist.nft`) permits required
  outbound targets; everything else is dropped.
- **Reproducibility:** the root filesystem is built by
  `infra/firecracker/rootfs-builder.sh` into a minimal, deterministic
  image; the VM spec lives in `infra/firecracker/vm-config.json`.
- **Lifecycle:** the pool manager pre-warms VMs, the executor runs payloads
  with budgets, and teardown destroys the VM — state persists only through
  the sanctioned `state()` snapshot API.

This supersedes earlier gVisor/seccomp wording (D5). Shadow A/B candidates
run under the same sandbox with default 20 trading days (60 for D1+).

## Consequences

- Untrusted-code risk is bounded mechanically: even a fully compromised
  payload cannot exfiltrate credentials, touch the relay, alter files, or
  survive its run.
- The sandbox tests (Stage 16) must prove: blocked outbound egress,
  CPU/RAM/time kill enforcement, and absence of any order/account mutation
  capability from within the VM.
- Cold-start work lands on the pool manager (pre-warming), so the ~125 ms
  budget is a steady-state property, not a boot property.
- Firecracker requires KVM on the host; local dev environments without KVM
  fall back to the same contract implemented with a slower VM backend —
  the security properties (egress deny, no shared FS, resource caps) are
  identical.
