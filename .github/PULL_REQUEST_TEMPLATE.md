## Stage / scope

Which stage does this PR implement (e.g. `stage-05`)? List the exact items
from BUILD_STAGES it delivers. One stage per PR unless the owner says
otherwise.

## Done Check evidence

Paste the stage's Done Check command and its actual output:

```
$ <done-check command>
<output>
```

## Hard invariants (all must be checked)

- [ ] Zero plaintext secrets in code or logs
- [ ] Zero direct browser-to-venue credentials
- [ ] Zero order paths bypassing the 7-rail Execution Relay
- [ ] `monitoring/worldmonitor/` untouched (only `REPORT.md` authored)
- [ ] Zero code copied from AGPL/GPL sources or excluded libraries
      (vectorbt, backtesting.py, pandas-ta, hikyuu)
- [ ] Zero stubs, `TODO`s, or `pass`/`NotImplementedError` placeholders
- [ ] Zero references to the `backup` branch
- [ ] D-ID(s) implemented or touched are cited (docs/governance/DECISIONS_LOG.md)

## Test evidence

- [ ] Unit tests added/updated and green
- [ ] Integration/contract/replay tests green where the stage requires them
- [ ] Performance/SLA assertions green where the stage requires them

## Notes for reviewer

Anything surprising, any trade-offs made, and any follow-up stages that
depend on this one.
