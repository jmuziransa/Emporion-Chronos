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

**Severity ladder (§64.5):** S1 money-wrong (page immediately, two-person
rule, postmortem names the missing fixture) · S2 money-adjacent-wrong
(same-day triage) · S3 trust-wrong — a label that lies (same-day, always;
inferred shown as declared, paper as live, emulated as native) · S4 the
backlog.
