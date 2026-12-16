"""The execution relay — the one rail every surface converges on (Plan §18,
§48). Every order from every surface (chart, ticket, Pine strategy, bot,
copy leg, agent, competition) enters as an intent with a client order id
and passes the same seven rails, in the same fixed order, before any venue
sees it."""

from .audit import AuditChain, verify_chain, head_anchor
from .rails import (RailOutcome, RailRejection, RailsResult, run_rails,
                    is_exit, RAIL_ORDER, REJECTION_CATALOG)
from .relay import Relay, RelayResult, OrderIntent, build_intent

__all__ = [
    "AuditChain", "verify_chain", "head_anchor",
    "RailOutcome", "RailRejection", "RailsResult", "run_rails", "is_exit",
    "RAIL_ORDER", "REJECTION_CATALOG",
    "Relay", "RelayResult", "OrderIntent", "build_intent",
]
