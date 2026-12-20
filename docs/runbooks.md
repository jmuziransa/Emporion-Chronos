# Runbook Catalog

> Master Plan §69 (Appendix A). Every runbook the plan names, with its
> trigger and its drill. Each runbook's full text lives beside the feature it
> operates (see `backend/app/*/RUNBOOK.md` as they land) and is rehearsed on
> the game-day calendar (§63.2): monthly venue-failure and alert-path drills,
> quarterly chaos suite + KEK rotation + reconciliation-divergence hunt,
> annual full restore test.

| Runbook | Pages when | Drilled |
| --- | --- | --- |
| Venue-stream loss (per venue) | Stream heartbeat lost or quarantine rate spikes | Monthly, one venue at random |
| Credential-expiry storm | Re-auth queue above threshold or vendor rotation notice | Quarterly, in the chaos suite |
| Rule-library error | A firm entry is reported wrong or contradicts venue behavior | Quarterly, seeded error + disclosure flow |
| Developer-Program throttle | Rate telemetry approaching the program ceiling | Quarterly, synthetic throttle on staging |
| Order path unknown-state | Network partition between relay and venue | Quarterly, partition drill with reconciliation timing |
| Copy-engine crash recovery | Engine process death with active groups | Quarterly, kill-and-time drill (§46.8) |
| Key rotation ceremony | Scheduled (90-day data keys, annual KEK) and on-demand | Quarterly KEK drill on staging |
| Incident review (security) | Verification failure, credential mismatch, escape attempt | Annually retrospective; on event |
| Data gap / backfill | Gap record opens on any instrument | Monthly, synthetic gap in the suite |
| Kill switch (each level) | Operator or user action; chaos drill | Quarterly, each level once |
| Alert-path failure | Delivery budget miss or ledger dispute | Monthly, synthetic critical event |
| Restore / DR | RPO or RTO verification due | Annually, full restore to staging |
| WorldMonitor profile down | Monitor health endpoint stale > 30 min | Quarterly, with the chaos suite — degraded display only, never a trading risk (§63.5) |

## Operational procedures added with the hardening pass

These are the ones a human actually performs. Each names its trigger, its
command, and how to tell it worked.

### A fresh install, from nothing

**Trigger:** first deploy, or a database restore onto an empty volume.

```bash
cp .env.example .env      # fill EMPORION_SECRET_KEY and EMPORION_VAULT_KEY
docker compose up --build
```

The app bootstraps the venues and the core instruments itself
(`python -m app.core.bootstrap` does it explicitly). The **first** signup
receives the operator flag when `EMPORION_ALLOW_FIRST_USER_OPERATOR` is on —
then turn it off in `.env` and restart, so no later signup inherits it.

Worked when: `GET /api/venues` lists `paper`, `GET /api/market/instruments`
lists EURUSD, and a market order on a paper account returns `201` with a fill.
CI's `first-run` job does exactly this on an empty database every push.

### A user loses a device

```bash
curl -X POST  $API/api/auth/logout                       -H "Authorization: Bearer $TOKEN"
curl -X DELETE $API/api/auth/sessions/$SESSION_ID        -H "Authorization: Bearer $TOKEN"
```

The revoked token fails the next request with `rail: "session"`. There is no
"wait for expiry" — the session row is the authority.

### Enrolling the second factor

`POST /api/auth/totp/enroll` returns a secret and an `otpauth://` URI; scan it,
then `POST /api/auth/totp/verify` with a code and the secret. Until verify
succeeds the secret is not stored, so a wrong QR code cannot lock the account.
Removing it needs a current code (`POST /api/auth/totp/disable`).

### Going live on an account

1. Attest the account's API trading (`PATCH /api/accounts/{id}`).
2. `POST /api/accounts/{id}/live-ceremony` — five answers, the typed phrase
   `TRADE LIVE <LABEL>`, and a code if 2FA is enrolled.
3. Wait the cooling delay (`EMPORION_LIVE_CEREMONY_COOLING_S`, 24 h by
   default), then `POST …/confirm` with a fresh code.

The permission decays after 180 days and reads "revoked, renew" — that is the
design, not a bug. Every step is on the audit chain (`kind: "ceremony"`).

### Verifying the audit chain

```bash
curl $API/api/audit/verify -H "Authorization: Bearer $OPERATOR_TOKEN"
```

Returns `{ok, broken_at, head_hash, anchored}`. Record `head_hash` off-host
daily (§23.4): the answer is only evidence if somebody kept the expectation.
A non-`ok` result is S1.

### The sidecar is "degraded" / Pine validation says 503

`GET /health` on the sidecar reports `degraded` when it cannot load the
vendored PineTS bundle from `assistance/PineTS/dist/pinets.dev.cjs` (D30). The
core is unaffected — Pine validation, backtests and the library's editor
surface answer `503` with `rail: "sidecar"` and that remedy. Fix:

```bash
cd assistance/PineTS && npm ci && npm run build:dev:cjs
docker compose restart sidecar
```

### Rotating secrets

* **Signing key** — replace `EMPORION_SECRET_KEY` and restart. Every token is
  invalidated at once, which is the point; announce it.
* **Vault key** — never edit the environment alone: stored credentials are
  sealed with the old key. Use `CredentialVault.rotate_master(new_vault)` (the
  rotation re-seals every row), then swap the variable and restart.
* **Terminal token** — `POST /api/fleet/terminals/{id}/rotate-token` returns
  the new token once; the old hash stops matching immediately.

### A notebook query looks like it is trying to escape

The kernel refuses with a reason naming the identifier, the run records
`ok: false`, and no data leaves. Treat it as a security event (§64.5 S3 at
least): `docs/security.md` §6 explains what the kernel can and cannot reach.

**Severity ladder (§64.5):** S1 money-wrong (page immediately, two-person
rule, postmortem names the missing fixture) · S2 money-adjacent-wrong
(same-day triage) · S3 trust-wrong — a label that lies (same-day, always;
inferred shown as declared, paper as live, emulated as native) · S4 the
backlog.
