"""The ticket's risk calculator (Plan §35.2) — position size from equity,
risk percent, and stop distance, floored to the venue's lot step.

The sizing rule is the plan's, verbatim: divide the dollar risk budget by
the stop's cost per lot, then FLOOR to the lot step — never round. Rounding
up would risk more than the budget the user typed; flooring risks at or
under it (0.6667 raw -> 0.66 lots -> $99 of a $100 budget). The same math
powers the API the ticket calls live, so what the user previews is exactly
what the ticket submits."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RiskCalc:
    equity: float = 10_000.0
    risk_pct: float = 1.0
    stop_pips: float = 15.0
    pip_value_per_lot: float = 10.0    # USD per pip per 1.0 lot (100k units), EURUSD convention
    contract_size: float = 100_000.0   # units per lot
    lot_step: float = 0.01
    price: float = 1.08432            # reference price for notional
    leverage: float = 30.0

    def size(self) -> dict[str, float]:
        import math

        risk_usd = self.equity * self.risk_pct / 100.0
        if self.stop_pips <= 0 or self.pip_value_per_lot <= 0:
            return {"risk_usd": risk_usd, "raw_lots": 0.0, "lots": 0.0,
                    "risk_at_fill": 0.0, "notional": 0.0, "margin": 0.0}
        raw_lots = risk_usd / (self.stop_pips * self.pip_value_per_lot)
        lots = math.floor(raw_lots / self.lot_step) * self.lot_step  # flooring, never rounding
        risk_at_fill = lots * self.stop_pips * self.pip_value_per_lot
        notional = lots * self.contract_size * self.price
        margin = notional / self.leverage if self.leverage > 0 else 0.0
        return {"risk_usd": risk_usd, "raw_lots": raw_lots, "lots": lots,
                "risk_at_fill": risk_at_fill, "notional": notional, "margin": margin}


def worked_example() -> dict[str, float]:
    """The plan's worked example (§35.2 / scripts/calc_v5.py): raw 0.6667
    -> floored 0.66 lots, risking $99 of the $100 budget, notional
    $71,565, margin $2,386 at 30x."""
    r = RiskCalc().size()
    assert abs(r["raw_lots"] - 0.6667) < 0.0001, r["raw_lots"]
    assert r["lots"] == 0.66, r["lots"]
    assert r["risk_at_fill"] <= r["risk_usd"] and r["risk_at_fill"] == 99.0, r["risk_at_fill"]
    assert abs(r["notional"] - 71_565) < 1.0, r["notional"]
    assert abs(r["margin"] - 2_386) < 1.0, r["margin"]
    return r
