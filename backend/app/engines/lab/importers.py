"""Best-effort EA (MQL4/MQL5) and Pine Script importers.

Static regex parsing only — these never pretend to fully understand the
source language. What they can extract:

  * trading symbol ("EURUSD", "BTCUSD", ...) — symbol comparisons, inputs
  * lot size — Lots/LotSize/Volumes inputs, default_qty (Pine)
  * stop-loss / take-profit — StopLoss/SL/TakeProfit/TP numbers (pips)
  * indicator hints — iRSI/iMA/iATR/iMACD/iStochastic (MQL) and
    ta.rsi/ta.sma/ta.ema/ta.atr/ta.macd/ta.bb/ta.stoch (Pine)

The output is always a *draft* builder config flagged "needs_review": the
user confirms/tunes it in the Strategy Lab UI before activation.
"""
from __future__ import annotations

import re
from typing import Any

__all__ = ["import_ea", "import_pine"]

# ------------------------------------------------------------------ heuristics

_SYMBOL_PREFIXES = ("EUR", "GBP", "USD", "AUD", "NZD", "CAD", "CHF", "JPY",
                    "BTC", "ETH", "XAU", "XAG", "XPT", "SOL", "XRP")
_KNOWN_SYMBOLS = {"US30", "NAS100", "SPX500", "GER40", "UK100", "JP225", "AAPL",
                  "TSLA", "MSFT", "NVDA", "AMZN", "META", "GOOGL"}

_EA_SYMBOL_RES = [
    re.compile(r"Symbol\s*\(\s*\)\s*==\s*[\"']([A-Za-z0-9._\-]+)[\"']"),
    re.compile(r"_Symbol\s*==\s*[\"']([A-Za-z0-9._\-]+)[\"']"),
    re.compile(r"(?i:\b(?:input|extern)\s+string\s+\w*[Ss]ymbol\w*\s*=\s*[\"']([A-Za-z0-9._\-]+)[\"'])"),
    re.compile(r"(?i:\b\w*[Ss]ymbol\w*\s*=\s*[\"']([A-Z0-9]{4,12})[\"'])"),
]
_PINE_SYMBOL_RES = [
    re.compile(r"(?i:\bsymbol\s*=\s*[\"'][A-Za-z0-9]*:([A-Za-z0-9._\-]+)[\"'])"),
    re.compile(r"(?i:\bsymbol\s*=\s*[\"']([A-Za-z0-9._\-]+)[\"'])"),
    re.compile(r"(?i:\bticker\s*=\s*[\"'][A-Za-z0-9]*:([A-Za-z0-9._\-]+)[\"'])"),
]
_LOT_RES = [
    re.compile(r"(?i:\b(?:input|extern)?\s*(?:double|float)?\s*\b(?:Lots|LotSize|lot_size|LotFixed|FixedLot)\s*=\s*([0-9]*\.?[0-9]+))"),
    re.compile(r"(?i:\bdefault_qty\s*=\s*([0-9]*\.?[0-9]+))"),
    re.compile(r"(?i:\bqty\s*=\s*([0-9]*\.?[0-9]+))"),
]
_SL_RES = [
    re.compile(r"(?i:\b(?:StopLoss|stop_loss|SL|sl_pips)\s*=\s*([0-9]*\.?[0-9]+))"),
    re.compile(r"(?i:\bstop\s*=\s*([0-9]*\.?[0-9]+)\s*\*)"),
]
_TP_RES = [
    re.compile(r"(?i:\b(?:TakeProfit|take_profit|TP|tp_pips)\s*=\s*([0-9]*\.?[0-9]+))"),
    re.compile(r"(?i:\blimit\s*=\s*([0-9]*\.?[0-9]+)\s*\*)"),
]

# indicator call -> (builder token factory, human name)
_EA_INDICATORS = [
    (re.compile(r"(?i:\biRSI\s*\(([^)]*)\))"), lambda a: f"rsi{_arg_period(a)}", "rsi"),
    (re.compile(r"(?i:\biMA\s*\(([^)]*)\))"), lambda a: f"sma{_arg_period(a)}", "ma"),
    (re.compile(r"(?i:\biATR\s*\(([^)]*)\))"), lambda a: f"atr{_arg_period(a)}", "atr"),
    (re.compile(r"(?i:\biMACD\s*\(([^)]*)\))"), lambda a: "macd", "macd"),
    (re.compile(r"(?i:\biStochastic\s*\(([^)]*)\))"), lambda a: "stoch_k", "stoch"),
    (re.compile(r"(?i:\biBands\s*\(([^)]*)\))"), lambda a: "bbands_lower", "bbands"),
]
_PINE_INDICATORS = [
    (re.compile(r"(?i:\bta\.rsi\s*\(([^)]*)\))"), lambda a: f"rsi{_pine_period(a)}", "rsi"),
    (re.compile(r"(?i:\bta\.sma\s*\(([^)]*)\))"), lambda a: f"sma{_pine_period(a)}", "sma"),
    (re.compile(r"(?i:\bta\.ema\s*\(([^)]*)\))"), lambda a: f"ema{_pine_period(a)}", "ema"),
    (re.compile(r"(?i:\bta\.atr\s*\(([^)]*)\))"), lambda a: f"atr{_pine_period(a)}", "atr"),
    (re.compile(r"(?i:\bta\.macd\s*\(([^)]*)\))"), lambda a: "macd", "macd"),
    (re.compile(r"(?i:\bta\.bb\s*\(([^)]*)\))"), lambda a: "bbands_lower", "bbands"),
    (re.compile(r"(?i:\bta\.stoch\s*\(([^)]*)\))"), lambda a: "stoch_k", "stoch"),
]


def _looks_like_symbol(token: str) -> bool:
    """Cheap classifier: FX/crypto/indices/US tickers, no broker suffixes."""
    token = token.split(".")[0].split("-")[0].split("#")[0]
    core = token.replace(".m", "").replace("-ecn", "").replace("micro", "").replace("pro", "")
    if not 3 <= len(core) <= 8 or not re.fullmatch(r"[A-Z0-9]+", core):
        return False
    if core in _KNOWN_SYMBOLS:
        return True
    return core[:3] in _SYMBOL_PREFIXES or core[-3:] in _SYMBOL_PREFIXES


def _arg_period(args: str) -> str:
    """First standalone number >= 2 inside an MQL indicator call."""
    for num in re.findall(r"\b(\d+(?:\.\d+)?)\b", args or ""):
        if float(num) >= 2:
            return f"_{int(float(num))}"
    return ""


def _pine_period(args: str) -> str:
    """First standalone number >= 2 inside a ta.* call."""
    return _arg_period(args)


def _first_match(patterns: list[re.Pattern], text: str) -> str | None:
    for pattern in patterns:
        m = pattern.search(text)
        if m:
            return m.group(1)
    return None


def _canonical_symbol(token: str) -> str:
    """Uppercase, drop exchange prefix and the USDT quote suffix
    (BINANCE:BTCUSDT -> BTCUSD)."""
    out = token.upper().split(":")[-1]
    return out[:-1] if out.endswith("USDT") else out


def _find_symbol(patterns: list[re.Pattern], text: str) -> str | None:
    hit = _first_match(patterns, text)
    if hit and _looks_like_symbol(_canonical_symbol(hit)):
        return _canonical_symbol(hit)
    # fallback: any quoted token that looks like a symbol
    for token in re.findall(r"[\"']([A-Za-z0-9._\-]{3,12})[\"']", text):
        cand = _canonical_symbol(token)
        if _looks_like_symbol(cand):
            return cand
    return None


def _draft_entry(indicator: str | None, kind: str) -> tuple[list[dict], list[dict]]:
    """Draft (entry, exit) rules around the first indicator hint found."""
    if not indicator:
        return [], []
    if indicator.startswith("rsi"):
        return [
            {"if": {"left": indicator, "op": "cross_below", "right": 30},
             "then": {"action": "buy", "size_pct": 2.0}},
        ], [
            {"if": {"left": indicator, "op": "cross_above", "right": 70},
             "then": {"action": "close"}},
        ]
    if indicator.startswith(("sma", "ema")):
        return [
            {"if": {"left": indicator, "op": "cross_above", "right": "close"},
             "then": {"action": "buy", "size_pct": 2.0}},
        ], [
            {"if": {"left": indicator, "op": "cross_below", "right": "close"},
             "then": {"action": "close"}},
        ]
    if indicator.startswith("atr"):
        return [
            {"if": {"left": "close", "op": "cross_above", "right": indicator},
             "then": {"action": "buy", "size_pct": 2.0}},
        ], [
            {"if": {"left": "close", "op": "cross_below", "right": indicator},
             "then": {"action": "close"}},
        ]
    if indicator in ("macd", "macd_signal"):
        return [
            {"if": {"left": "macd", "op": "cross_above", "right": "macd_signal"},
             "then": {"action": "buy", "size_pct": 2.0}},
        ], [
            {"if": {"left": "macd", "op": "cross_below", "right": "macd_signal"},
             "then": {"action": "close"}},
        ]
    if indicator.startswith(("stoch", "bbands")):
        return [
            {"if": {"left": indicator, "op": "cross_below", "right": 30},
             "then": {"action": "buy", "size_pct": 2.0}},
        ], [
            {"if": {"left": indicator, "op": "cross_above", "right": 70},
             "then": {"action": "close"}},
        ]
    return [], []


def _collect(text: str, patterns: list[tuple[re.Pattern, Any, str]]) -> tuple[list[str], str | None]:
    """Run indicator regexes; return (findings, first builder token)."""
    findings: list[str] = []
    first: str | None = None
    for pattern, tokener, label in patterns:
        for m in pattern.finditer(text):
            token = tokener(m.group(1))
            if not token:
                continue
            findings.append(f"indicator: {label} -> {token}")
            if first is None:
                first = token
    return findings, first


def _pips_to_pct(pips: float) -> float:
    """Approximate pips -> percent-of-price (1 pip ~= 0.01% of price)."""
    return round(pips * 0.01, 4)


def _build_result(text: str, symbol: str | None, lot: str | None, sl: str | None,
                  tp: str | None, indicator_findings: list[str], first_indicator: str | None,
                  dialect: str) -> dict:
    findings: list[str] = list(indicator_findings)
    rules, exit_rules = _draft_entry(first_indicator, dialect)
    then_extra: dict[str, Any] = {}
    if sl:
        then_extra["sl_pct"] = _pips_to_pct(float(sl))
        findings.append(f"stop loss: {sl} pips (approx {then_extra['sl_pct']}%)")
    if tp:
        then_extra["tp_pct"] = _pips_to_pct(float(tp))
        findings.append(f"take profit: {tp} pips (approx {then_extra['tp_pct']}%)")
    for rule in rules:
        rule["then"].update(then_extra)

    config: dict[str, Any] = {
        "rules": rules,
        "exit_rules": exit_rules,
        "risk": {},
    }
    if symbol:
        config["symbol"] = symbol
        findings.insert(0, f"symbol: {symbol}")
    if lot:
        config["risk"]["lot"] = float(lot)
        findings.insert(1, f"lot size: {lot}")
    if sl:
        config["risk"]["sl_pips"] = float(sl)
    if tp:
        config["risk"]["tp_pips"] = float(tp)
    if not findings:
        findings.append("nothing recognisable found — draft is empty")
    return {"ok": True, "config": config, "needs_review": True, "findings": findings}


def import_ea(text: str) -> dict:
    """Best-effort MQL4/MQL5 EA source -> builder-config draft."""
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "config": {}, "needs_review": True,
                "findings": ["empty EA source"]}
    symbol = _find_symbol(_EA_SYMBOL_RES, text)
    lot = _first_match(_LOT_RES, text)
    sl = _first_match(_SL_RES, text)
    tp = _first_match(_TP_RES, text)
    findings, first = _collect(text, _EA_INDICATORS)
    return _build_result(text, symbol, lot, sl, tp, findings, first, "ea")


def import_pine(text: str) -> dict:
    """Best-effort Pine Script v4/v5 source -> builder-config draft."""
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "config": {}, "needs_review": True,
                "findings": ["empty Pine source"]}
    symbol = _find_symbol(_PINE_SYMBOL_RES, text)
    lot = _first_match(_LOT_RES, text)
    sl = _first_match(_SL_RES, text)
    tp = _first_match(_TP_RES, text)
    findings, first = _collect(text, _PINE_INDICATORS)
    long_hint = bool(re.search(r"(?i:strategy\.(?:long|entry))", text))
    short_hint = bool(re.search(r"(?i:strategy\.(?:short|close))", text))
    findings.append(f"strategy calls: long={long_hint} short/exit={short_hint}")
    return _build_result(text, symbol, lot, sl, tp, findings, first, "pine")
