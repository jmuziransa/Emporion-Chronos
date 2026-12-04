"""QuickFIX — FIX protocol gateway plan (documented).

Facts (integration matrix): C++ FIX engine (QuickFIX License — permissive
MIT-like with attribution) with SWIG python bindings; FIX 4.0-5.0SP2 +
FIXT 1.1; stores for MySQL/Postgres/ODBC.  Wheels exist for some python
versions; otherwise C++ compile.  Config via ``*.cfg`` session files; the
message-cracker pattern is boilerplate-heavy.

FIX gateway plan for the execution engine (P2):
  1. ``pip install quickfix`` (wheel) — verify py3.12 support first;
  2. wrap ``quickfix.SocketInitiator + Application`` in a BrokerAdapter
     (same interface as brokers/mt5.py) — sessions configured per broker in
     ``app/data/fix/<broker>.cfg``;
  3. map NewOrderSingle (35=D) -> place_order, OrderCancelRequest (35=F) ->
     cancel_pending_order, replace (35=G) -> modify, ExecutionReport (35=8)
     -> events -> mirror tables;
  4. run the initiator in a dedicated thread with its own queue; never block
     the event loop.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "quickfix",
    "repo": "quickfix/quickfix",
    "license": "QuickFIX License (permissive MIT-like, attribution)",
    "language": "C++ (SWIG: python/ruby)",
    "integration": {
        "type": "python-lib (future FIX gateway)",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "pip install quickfix (wheels exist; C++ compile otherwise)",
    "plan": [
        "wrap SocketInitiator + Application as a BrokerAdapter (execution engine)",
        "session configs in app/data/fix/<broker>.cfg",
        "ExecutionReport (35=8) events -> bridge-style mirror tables",
    ],
    "gotchas": [
        "no wheel for every python version — check py3.12/3.13 before planning",
        "message cracker pattern is boilerplate-heavy",
        "stores (MySQL/Postgres/ODBC) unnecessary for us — file store is fine",
    ],
}
