"""Emporion Chronos — the Python core (Master Plan §12, tier 3).

The core owns: the engines (copying, execution, analytics, alerts, backtest,
bots), the venue adapters behind the eight-surface contract (§45), the relay
rails (§48.2), the credential vault (§23.1), the audit chain (§23.4), and the
data plane's writers (§50). It speaks to the Node sidecar over localhost REST
(§13) and to the venues through adapters only — never directly.
"""

__version__ = "0.1.0"
