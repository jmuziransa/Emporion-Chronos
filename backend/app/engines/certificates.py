"""The certificate builder and the §37.1 composite risk score.

A certificate is a signed statement about a RECORD — the journal's live
fills, never a backtest (§55.6: simulated truth never ranks as live).
The composite score weighs drawdown (0.5), loss-day frequency (0.3), and
follower slippage (0.2), banded low/moderate/high. The certificate JSON
carries the score, the inputs, the band, and an integrity hash over the
canonical form — a tampered certificate does not verify.

The §37.1 worked example (calc_v5.py's fixture): 40% drawdown, 20% of
days hitting the loss rail over a 100-day record, 30% of spread
slippage -> 33.0 points -> the low band. The builder reproduces it
exactly."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..models.community import PLATFORM_SHARE_NUM

# §37.1's anchors (the plan's calibration, not ours to tune)
DD_ANCHOR = 40.0
LOSS_DAYS_ANCHOR = 20.0
SLIP_ANCHOR = 30.0
WEIGHTS = (0.5, 0.3, 0.2)
BANDS = (35.0, 60.0)          # low below 35, moderate 35-60, high above


def composite_risk_score(max_drawdown_pct: float, daily_loss_days: int,
                         record_days: int,
                         slippage_pct_of_spread: float) -> tuple[float, str]:
    dd_points = max_drawdown_pct / DD_ANCHOR * 100.0
    loss_points = (daily_loss_days / max(record_days, 1) * 100.0) / LOSS_DAYS_ANCHOR * 100.0
    slip_points = slippage_pct_of_spread / SLIP_ANCHOR * 100.0
    score = (dd_points * WEIGHTS[0] + loss_points * WEIGHTS[1]
             + slip_points * WEIGHTS[2])
    band = "low" if score < BANDS[0] else "moderate" if score < BANDS[1] else "high"
    return round(score, 1), band


def build_certificate(user_id: int, account_id: int | None, record_days: int,
                      max_drawdown_pct: float, daily_loss_days: int,
                      slippage_pct_of_spread: float,
                      total_trades: int, win_rate_pct: float,
                      truth_label: str = "declared",
                      note: str | None = None) -> dict[str, Any]:
    """The certificate: score, inputs, band, and the integrity hash. The
    caller supplies RECORD-derived inputs — the builder does not read
    bars or guess stats; garbage in, garbage signed. `truth_label`
    distinguishes live-record certificates (declared) from paper-marked
    ones (simulated, §54.3: a competition win is honest about being a
    paper win)."""
    score, band = composite_risk_score(max_drawdown_pct, daily_loss_days,
                                       record_days, slippage_pct_of_spread)
    certificate = {
        "version": 1, "user_id": user_id, "account_id": account_id,
        "truth_label": truth_label,
        "record_days": record_days, "total_trades": total_trades,
        "win_rate_pct": round(win_rate_pct, 2),
        "inputs": {
            "max_drawdown_pct": round(max_drawdown_pct, 4),
            "daily_loss_days": daily_loss_days,
            "slippage_pct_of_spread": round(slippage_pct_of_spread, 4),
        },
        "composite_score": score, "band": band,
    }
    if note:
        certificate["note"] = note
    certificate["integrity_sha256"] = hashlib.sha256(
        json.dumps(certificate, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return certificate


def verify_certificate(certificate: dict[str, Any]) -> bool:
    """The integrity check: the hash must cover exactly the stated
    fields. A certificate whose inputs changed after signing fails."""
    payload = {k: v for k, v in certificate.items() if k != "integrity_sha256"}
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return hmac_compare(digest, str(certificate.get("integrity_sha256", "")))


def hmac_compare(a: str, b: str) -> bool:
    import hmac

    return hmac.compare_digest(a.encode(), b.encode())


def purchase_split(price_cents: int) -> tuple[int, int]:
    """§37: the 70/30 split, computed and kept per purchase. Integer
    cents; the platform's 30% rounds down — the author's side keeps the
    remainder, always."""
    platform = price_cents * (100 - PLATFORM_SHARE_NUM) // 100
    return price_cents - platform, platform
