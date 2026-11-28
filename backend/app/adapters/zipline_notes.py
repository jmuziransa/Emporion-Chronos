"""zipline-reloaded — maintained Zipline backtester (documented).

Facts (integration matrix): ``zipline`` package maintained by stefan-jansen
(Apache-2.0): pipeline API (factors/filters), bundle data ingestion
(``ingest``), ``run_algorithm(start, end, initialize, handle_data,
capital_base, data_frequency)``.  py 3.9-3.12; daily-bar focused.

Position for us: P2 python-lib alternative to vectorbt for pipeline/factor-
style research — mostly superseded by qlib for our factor workflows.  Keep
documented; revisit if we need zipline's Pipeline semantics.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "zipline-reloaded",
    "repo": "stefan-jansen/zipline-reloaded",
    "license": "Apache-2.0",
    "language": "Python 3.9-3.12",
    "integration": {
        "type": "python-lib (optional, P2)",
        "effort": "medium",
        "priority": "P2",
    },
    "install": "pip install zipline-reloaded",
    "plan": [
        "optional alternative backtest backend for pipeline/factor strategies",
        "would run in a subprocess (bundle ingestion writes its own data dir)",
    ],
    "gotchas": [
        "daily-bar focused; bundle ingestion is a separate heavyweight step",
        "mostly superseded by qlib for our factor research",
    ],
}
