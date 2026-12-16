"""The copy engine — Phase 0 options first (Plan §8), then the account-
generalized v2 (§46) in the Phase 1 build.

`filters` resolves the Phase 0 planner-stage options before sizing (§8.1);
`sizing` carries the lot refiner (§8.2); `deferral` is the delay-controls
mechanism (§8.3) — the same defer machinery the news filter needs (§6.2)."""

from .filters import FilterOutcome, apply_filters, symbol_matches
from .sizing import SizingInput, clamp_volume, compute_volume, size_from_profiles
from .deferral import defer_intent, due_intents, mark_deferred
from .planner import PlanResult, log_decision, plan_group, plan_leg

__all__ = [
    "FilterOutcome", "apply_filters", "symbol_matches",
    "SizingInput", "compute_volume", "clamp_volume", "size_from_profiles",
    "defer_intent", "due_intents", "mark_deferred",
    "PlanResult", "log_decision", "plan_group", "plan_leg",
]
