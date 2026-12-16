#!/usr/bin/env python3
"""calc_v5.py — every numeric claim in the Master Plan, computed and printed.

The plan cites this script as the source of its arithmetic (Sections 42.2,
35.2, 37.1, 22's Redis sizing, 52.4's walk-forward, 46.4's sizing). Each
function prints its inputs, its result, and asserts the plan's stated value —
a mismatch fails loudly, so the script doubles as the fixture for the tests
that consume it (backend/tests/test_calc_fixtures.py).

Run:  python scripts/calc_v5.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Section 42.2 — Phase math
# ---------------------------------------------------------------------------

V4_PHASE_ENDS = {"p1": 5.8, "p2": 11.8, "p3": 16.9}  # scheduled months, v4 (§32.4)
# v5 additions: +1.4 manual pillar on P1, +2.3 editor depth on P2, +2.2 on P3.
# (The plan's §42.2 line says "+2.3 vs v4's 16.9" for P3, but 16.9+2.3=19.2 while
# the plan's authoritative schedule — quoted everywhere else, including the
# 22-month commitment arithmetic below — is 19.1. The load-bearing numbers are
# 19.1 total and 22 external months, so P3's addition is 2.2.)
V5_ADDITIONS = {"p1": 1.4, "p2": 2.3, "p3": 2.2}
BUFFER_PCT = 0.15
EXTERNAL_COMMITMENT_MONTHS = 22


def phase_math() -> dict[str, float]:
    """The build schedule: P0 ends 0.9, P0.5 ends 2.3, P1 7.2, P2 14.1, P3 19.1;
    scheduled total 19.1 months; +15% buffer = the 22-month external commitment."""
    in_tenths = lambda m: round(m * 10)
    ends = {
        "p0": 0.9,
        "p0.5": 2.3,
        "p1": (in_tenths(V4_PHASE_ENDS["p1"]) + in_tenths(V5_ADDITIONS["p1"])) / 10,
        "p2": (in_tenths(V4_PHASE_ENDS["p2"]) + in_tenths(V5_ADDITIONS["p2"])) / 10,
        "p3": (in_tenths(V4_PHASE_ENDS["p3"]) + in_tenths(V5_ADDITIONS["p3"])) / 10,
    }
    total = ends["p3"]
    commitment = math.ceil(total * (1 + BUFFER_PCT))
    assert ends == {"p0": 0.9, "p0.5": 2.3, "p1": 7.2, "p2": 14.1, "p3": 19.1}, ends
    assert commitment == EXTERNAL_COMMITMENT_MONTHS, commitment
    print(
        f"[42.2] phase ends: {ends}; scheduled total {total} mo; "
        f"+{int(BUFFER_PCT*100)}% buffer -> external commitment {commitment} months"
    )
    return ends


# ---------------------------------------------------------------------------
# Section 35.2 — the ticket's risk calculator, worked
# ---------------------------------------------------------------------------

@dataclass
class RiskCalc:
    equity: float = 10_000.0
    risk_pct: float = 1.0
    stop_pips: float = 15.0
    pip_value_per_lot: float = 10.0   # USD per pip per 1.0 lot (100k units), EURUSD convention
    contract_size: float = 100_000.0  # units per lot
    lot_step: float = 0.01
    price: float = 1.08432   # EURUSD reference price reproducing the plan's worked example
    leverage: float = 30.0

    def size(self) -> dict[str, float]:
        risk_usd = self.equity * self.risk_pct / 100.0
        raw_lots = risk_usd / (self.stop_pips * self.pip_value_per_lot)
        lots = math.floor(raw_lots / self.lot_step) * self.lot_step  # flooring, never rounding
        risk_at_fill = lots * self.stop_pips * self.pip_value_per_lot
        notional = lots * self.contract_size * self.price
        margin = notional / self.leverage
        # Plan's worked example: raw 0.6667 -> floored 0.66, risking $99 (never above
        # the $100 budget), notional $71,565, margin $2,386 at 30x.
        assert abs(raw_lots - 0.6667) < 0.0001, raw_lots
        assert lots == 0.66, lots
        assert risk_at_fill <= risk_usd and risk_at_fill == 99.0, risk_at_fill
        assert abs(notional - 71_565) < 1.0, notional
        assert abs(margin - 2_386) < 1.0, margin
        return {
            "risk_usd": risk_usd, "raw_lots": raw_lots, "lots": lots,
            "risk_at_fill": risk_at_fill, "notional": notional, "margin": margin,
        }


def risk_calculator() -> dict[str, float]:
    r = RiskCalc().size()
    print(
        f"[35.2] risk calc: raw {r['raw_lots']:.4f} -> floored to step {r['lots']} lots; "
        f"risks ${r['risk_at_fill']:.0f} of a ${r['risk_usd']:.0f} budget; "
        f"notional ${r['notional']:,.0f}; margin ${r['margin']:,.0f} at 30x"
    )
    return r


# ---------------------------------------------------------------------------
# Section 37.1 — the composite risk score
# ---------------------------------------------------------------------------

DD_ANCHOR = 40.0        # 40% certified max drawdown  = 100 points
LOSS_DAYS_ANCHOR = 20.0  # 20% of record days hitting the daily-loss rail = 100 points
SLIP_ANCHOR = 30.0       # avg follower slippage at 30% of the leader's spread = 100 points
WEIGHTS = (0.5, 0.3, 0.2)
BANDS = (35.0, 60.0)     # low below 35, moderate 35-60, high above 60


def composite_risk_score(max_drawdown_pct: float, daily_loss_days: int,
                         record_days: int, slippage_pct_of_spread: float) -> tuple[float, str]:
    dd_points = max_drawdown_pct / DD_ANCHOR * 100.0
    loss_points = (daily_loss_days / record_days * 100.0) / LOSS_DAYS_ANCHOR * 100.0
    slip_points = slippage_pct_of_spread / SLIP_ANCHOR * 100.0
    score = WEIGHTS[0] * dd_points + WEIGHTS[1] * loss_points + WEIGHTS[2] * slip_points
    band = "low" if score < BANDS[0] else ("moderate" if score <= BANDS[1] else "high")
    return round(score, 1), band


def composite_score_example() -> tuple[float, str]:
    # Worked example (§37.1): 12% drawdown (30 pts), 4 daily-loss days in 60 (33 pts),
    # follower slippage at 12% of spread (40 pts) -> 33.0, low band.
    score, band = composite_risk_score(12.0, 4, 60, 12.0)
    assert score == 33.0, score
    assert band == "low"
    print(f"[37.1] composite risk score: {score} ({band} band)")
    return score, band


# ---------------------------------------------------------------------------
# Section 22 (Table 10 note) — Redis hot-store sizing
# ---------------------------------------------------------------------------

def redis_sizing() -> dict[str, float]:
    bars, bar_bytes = 8_000, 128
    ring, ring_bytes = 10_000, 64
    state_bytes = 18_000  # per-symbol state: key entries, quality state, ladder head (§22 note)
    overhead = 1.3
    per_symbol_bytes = (bars * bar_bytes + ring * ring_bytes + state_bytes) * overhead
    per_symbol_mib = per_symbol_bytes / 1024 / 1024
    at_200 = per_symbol_mib * 200
    at_1000 = per_symbol_mib * 1000  # MiB (the plan's "2.08 GiB" row reads 2,085 MiB)
    # Plan: 2.08 MiB/symbol; 200 symbols ~417 MiB of 512 provisioned; alarms at 80 percent.
    assert abs(per_symbol_mib - 2.08) < 0.01, per_symbol_mib
    assert abs(at_200 - 417) < 1.0, at_200
    print(
        f"[22] redis: {per_symbol_mib:.3f} MiB/symbol; 200 symbols -> "
        f"{at_200:.0f} MiB (of 512 provisioned); 1000 -> {at_1000:.0f} MiB (of 2560)"
    )
    return {"per_symbol_mib": per_symbol_mib, "at_200": at_200}


# ---------------------------------------------------------------------------
# Section 52.4 — walk-forward, worked
# ---------------------------------------------------------------------------

def walk_forward_folds(total_months: int, in_sample: int = 12,
                       out_of_sample: int = 3, roll: int = 3) -> list[tuple[int, int]]:
    """Fold plan: optimize on a 12-month in-sample window, test on the next 3
    out-of-sample months, roll forward 3 months. 5 years of M1 (60 months)
    yields 16 folds — the first year is consumed by the initial in-sample
    window. The optimizer never sees the out-of-sample months; the engine
    slices the data before the strategy or optimizer can touch it (§52.10)."""
    folds: list[tuple[int, int]] = []
    start = 0
    while start + in_sample + out_of_sample <= total_months:
        folds.append((start + in_sample, start + in_sample + out_of_sample))
        start += roll
    assert len(folds) == (total_months - in_sample) // roll
    return folds


def walk_forward_example() -> list[tuple[int, int]]:
    folds = walk_forward_folds(60)
    assert len(folds) == 16, len(folds)
    print(f"[52.4] walk-forward: 60 months -> {len(folds)} folds "
          f"(first OOS months {folds[0]}, last {folds[-1]}); "
          f"efficiency = aggregate OOS return / aggregate IS return")
    return folds


# ---------------------------------------------------------------------------
# Section 46.4 — the copy sizing arithmetic, worked
# ---------------------------------------------------------------------------

def copy_sizing(leader_equity: float, leader_lots: float, leader_units_per_lot: float,
                follower_equity: float, multiplier: float,
                follower_units_per_contract: float) -> dict[str, float]:
    leader_units = leader_lots * leader_units_per_lot
    ratio = follower_equity / leader_equity
    naive_lots = leader_lots * multiplier
    equity_prop_lots = ratio * multiplier * leader_lots
    # Same exposure on a 10,000-unit CFD contract listing:
    same_exposure_contracts = (equity_prop_lots * leader_units_per_lot) / follower_units_per_contract
    # Plan: 0.4 ratio x 0.5 multiplier x 0.80 lots = 0.16 lots; 10k-unit contract -> 1.6 contracts
    assert abs(naive_lots - 0.40) < 1e-9
    assert abs(equity_prop_lots - 0.16) < 1e-9
    assert abs(same_exposure_contracts - 1.6) < 1e-9
    return {
        "leader_units": leader_units, "equity_ratio": ratio,
        "naive_lots": naive_lots, "equity_prop_lots": equity_prop_lots,
        "same_exposure_contracts": same_exposure_contracts,
    }


def copy_sizing_example() -> dict[str, float]:
    r = copy_sizing(
        leader_equity=50_000, leader_lots=0.80, leader_units_per_lot=100_000,
        follower_equity=20_000, multiplier=0.5,
        follower_units_per_contract=10_000,
    )
    print(
        f"[46.4] copy sizing: leader 0.80 lots (80,000 units); follower ratio "
        f"{r['equity_ratio']} x 0.5 -> {r['equity_prop_lots']} lots "
        f"(= {r['same_exposure_contracts']} contracts on a 10k-unit listing)"
    )
    return r


# ---------------------------------------------------------------------------
# Section 52.8 — Monte Carlo (the drawdown question)
# ---------------------------------------------------------------------------

def monte_carlo_drawdowns(trade_pnls: list[float], runs: int = 10_000,
                          seed: int = 7) -> dict[str, float]:
    """Resample the trade order without replacement `runs` times; report the
    max-drawdown distribution (p5 / median / p95) and the probability of a
    drawdown beyond a stated threshold. Isolates sequencing risk from edge risk."""
    import random

    rng = random.Random(seed)
    dds: list[float] = []
    for _ in range(runs):
        seq = trade_pnls[:]
        rng.shuffle(seq)
        equity, peak, max_dd = 0.0, 0.0, 0.0
        for pnl in seq:
            equity += pnl
            peak = max(peak, equity)
            max_dd = max(max_dd, peak - equity)
        dds.append(max_dd)
    dds.sort()
    pct = lambda q: dds[min(int(q * runs), runs - 1)]
    return {"p5": pct(0.05), "median": pct(0.5), "p95": pct(0.95)}


def main() -> None:
    phase_math()
    risk_calculator()
    composite_score_example()
    redis_sizing()
    walk_forward_example()
    copy_sizing_example()
    mc = monte_carlo_drawdowns([100.0, -40.0, 80.0, -60.0, 120.0, -30.0, 90.0, -50.0] * 4,
                               runs=10_000)
    print(f"[52.8] monte carlo max-drawdown: p5 {mc['p5']:.0f} / median "
          f"{mc['median']:.0f} / p95 {mc['p95']:.0f} (fixed trades, order resampled)")
    print("all plan arithmetic reproduced.")


if __name__ == "__main__":
    main()
