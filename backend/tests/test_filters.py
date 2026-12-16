"""§8.1 — symbol, magic and comment filters: pure planner functions, tested
at the exact semantics the teardown table (§3.2) documents."""

from app.engines.copying import apply_filters, symbol_matches

BASE_FILTERS = {
    "symbols": {"allow": [], "deny": [], "map": {}},
    "magic": {"allow": [], "deny": []},
    "comments": {"allow": [], "deny": []},
    "direction": "same",
}


def test_no_filters_passes_everything():
    out = apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, BASE_FILTERS)
    assert out.allowed and out.mapped_symbol == "EURUSD"


def test_symbol_allow_list_wins():
    filters = {**BASE_FILTERS, "symbols": {"allow": ["EURUSD"], "deny": [], "map": {}}}
    assert apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters).allowed
    out = apply_filters({"symbol": "GBPUSD", "magic": None, "comment": ""}, filters)
    assert not out.allowed and "not in allow list" in out.reason


def test_symbol_deny_blocks():
    filters = {**BASE_FILTERS, "symbols": {"allow": [], "deny": ["XAU*"], "map": {}}}
    out = apply_filters({"symbol": "XAUUSD", "magic": None, "comment": ""}, filters)
    assert not out.allowed and "denied" in out.reason
    assert apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters).allowed


def test_symbol_mapping_translates():
    """§45.3: EURUSD on MT5 and EURUSD.x on cTrader are one instrument with
    two names — the profile translates, exact key first."""
    filters = {**BASE_FILTERS, "symbols": {"allow": [], "deny": [], "map": {"EURUSD": "EURUSD.x"}}}
    out = apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters)
    assert out.allowed and out.mapped_symbol == "EURUSD.x"


def test_symbol_mapping_fuzzy_when_no_exact_key():
    filters = {**BASE_FILTERS, "symbols": {"allow": [], "deny": [],
                                           "map": {"EUR/USD": "EURUSD.raw"}}}
    out = apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters)
    assert out.allowed and out.mapped_symbol == "EURUSD.raw"


def test_magic_allow_list_requires_match():
    filters = {**BASE_FILTERS, "magic": {"allow": [12345], "deny": []}}
    assert apply_filters({"symbol": "EURUSD", "magic": 12345, "comment": ""}, filters).allowed
    out = apply_filters({"symbol": "EURUSD", "magic": 99999, "comment": ""}, filters)
    assert not out.allowed and "magic" in out.reason
    # a non-MT5 trade (no magic) does not pass a magic allow list
    out = apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters)
    assert not out.allowed


def test_magic_without_allow_passes_none():
    filters = {**BASE_FILTERS, "magic": {"allow": [], "deny": []}}
    assert apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters).allowed


def test_magic_deny():
    filters = {**BASE_FILTERS, "magic": {"allow": [], "deny": [777]}}
    out = apply_filters({"symbol": "EURUSD", "magic": 777, "comment": ""}, filters)
    assert not out.allowed and "denied" in out.reason


def test_comment_patterns_substring():
    filters = {**BASE_FILTERS, "comments": {"allow": ["gold"], "deny": []}}
    assert apply_filters({"symbol": "XAUUSD", "magic": None, "comment": "gold breakout"}, filters).allowed
    out = apply_filters({"symbol": "XAUUSD", "magic": None, "comment": "silver"}, filters)
    assert not out.allowed and "comment" in out.reason


def test_comment_deny():
    filters = {**BASE_FILTERS, "comments": {"allow": [], "deny": ["internal"]}}
    out = apply_filters({"symbol": "EURUSD", "magic": None, "comment": "internal hedge"}, filters)
    assert not out.allowed


def test_direction_mode_rides_along():
    """§49.13: the inverse leg negates the diff's side — labeled advanced,
    confirmed upstream; the planner applies it downstream."""
    filters = {**BASE_FILTERS, "direction": "inverse"}
    out = apply_filters({"symbol": "EURUSD", "magic": None, "comment": ""}, filters)
    assert out.allowed and out.direction == "inverse"


def test_symbol_matches_tolerates_conventions():
    assert symbol_matches("EURUSD", "EURUSD")
    assert symbol_matches("EURUSD", "EUR/USD")
    assert symbol_matches("EURUSD", "eurusd")
    assert not symbol_matches("EURUSD", "GBPUSD")
