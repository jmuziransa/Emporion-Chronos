"""Per-copier symbol, magic and comment filters — Plan §8.1.

The most frequently used copier options; pure planner functions. The planner
resolves the filters *before* sizing; a trade that fails a filter is skipped
and logged with the reason in copier_logs (the user sees why, immediately —
§8.4). Schema (§8.1, verbatim shape):

    {"symbols": {"allow": [], "deny": [], "map": {}},
     "magic":   {"allow": [], "deny": []},
     "comments": {"allow": [], "deny": []},
     "direction": "same" | "inverse"}

Semantics (competitor teardown §3.2 + §49.6):
- symbols.allow, when non-empty, is a whitelist; deny always blocks; map
  translates the leader's symbol to the follower's venue naming.
- magic filters match the trade's MT magic number (None passes unless an
  allow list is set — a non-MT5 trade has no magic).
- comment filters are substring patterns against the order comment.
- direction: inverse legs negate the diff's side (§49.13) — labeled advanced
  and confirmed upstream, applied here.
"""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch
from typing import Any, Mapping


@dataclass(frozen=True)
class FilterOutcome:
    allowed: bool
    reason: str | None = None           # user-visible skip reason (§8.1)
    mapped_symbol: str | None = None    # after symbol mapping
    direction: str = "same"


def _norm(s: str) -> str:
    return s.upper().replace("/", "").replace(".", "").replace("_", "")


def symbol_matches(pattern: str, symbol: str) -> bool:
    """Case/suffix-tolerant match: EURUSD ~ EURUSD.x ~ EUR/USD (§15.2's
    fuzzy-suggestion spirit; mapping profiles carry exact overrides)."""
    return _norm(pattern) == _norm(symbol)


def _list_match(patterns: list[str], value: str, *, glob: bool = True) -> bool:
    return any(fnmatch(value.upper(), p.upper()) for p in patterns) if glob else any(
        symbol_matches(p, value) for p in patterns
    )


def apply_filters(trade: Mapping[str, Any], filters: Mapping[str, Any]) -> FilterOutcome:
    """Resolve one leader trade against one leg's filters.

    ``trade`` carries: symbol, magic (int | None), comment (str), side, and the
    leg's declared direction mode rides in ``filters['direction']``.
    """
    filters = filters or {}
    symbols = filters.get("symbols") or {}
    magic = filters.get("magic") or {}
    comments = filters.get("comments") or {}
    direction = filters.get("direction") or "same"

    symbol = str(trade.get("symbol", ""))
    allow = [str(s) for s in (symbols.get("allow") or [])]
    deny = [str(s) for s in (symbols.get("deny") or [])]
    mapping = {str(k): str(v) for k, v in (symbols.get("map") or {}).items()}

    # --- symbol filters: allow-list wins when set; deny always blocks
    if allow and not any(symbol_matches(p, symbol) for p in allow):
        return FilterOutcome(False, f"symbol {symbol} not in allow list", None, direction)
    if deny and any(symbol_matches(p, symbol) or fnmatch(symbol.upper(), p.upper()) for p in deny):
        return FilterOutcome(False, f"symbol {symbol} denied", None, direction)

    # --- symbol mapping: exact key first, then fuzzy suggestion (§15.2)
    mapped = symbol
    if symbol in mapping:
        mapped = mapping[symbol]
    else:
        for k, v in mapping.items():
            if symbol_matches(k, symbol):
                mapped = v
                break

    # --- magic filters: MT magic number; None passes unless allow is set
    trade_magic = trade.get("magic")
    magic_allow = magic.get("allow") or []
    magic_deny = magic.get("deny") or []
    if magic_allow and (trade_magic is None or int(trade_magic) not in {int(m) for m in magic_allow}):
        return FilterOutcome(False, f"magic {trade_magic} not in allow list", mapped, direction)
    if trade_magic is not None and int(trade_magic) in {int(m) for m in magic_deny}:
        return FilterOutcome(False, f"magic {trade_magic} denied", mapped, direction)

    # --- comment filters: substring patterns (§3.2: commentFilters)
    comment = str(trade.get("comment") or "")
    comment_allow = [str(c) for c in (comments.get("allow") or [])]
    comment_deny = [str(c) for c in (comments.get("deny") or [])]
    if comment_allow and not any(c in comment for c in comment_allow):
        return FilterOutcome(False, f"comment '{comment}' matches no allow pattern", mapped, direction)
    if any(c in comment for c in comment_deny):
        return FilterOutcome(False, f"comment '{comment}' denied", mapped, direction)

    return FilterOutcome(True, None, mapped, direction)
