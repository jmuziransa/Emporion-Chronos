"""The practice engines (Plan §54.2–54.4, §37.5) — competitions and
prop-firm-sim challenges, both as paper accounts with rules attached.

The unifying rule (§54.2, the paper-everywhere rule): a competition
account is a paper account whose rails ARE the ruleset; a challenge
account is a paper account with a firm profile's overlay. The rules the
platform CANNOT enforce are rejected at creation and never kept quietly
(§54.3's "unverifiable" discipline); the rules it CAN enforce are the
same seven rails every surface rides. Standings freeze at close with the
tie-break displayed beforehand; winners publish as paper-marked
certificates — signed like live ones, marked simulated, per §55.6."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engines.portfolio import fifo_tax_report
from ..models.identity import utcnow
from ..models.market import Bar, Instrument
from ..models.practice import Challenge, Competition, CompetitionEntry, FirmProfile
from ..models.trading import Account, Fill, Order, Position, Venue

logger = logging.getLogger(__name__)

# §54.3: the computable ruleset vocabulary. Anything outside it is
# unverifiable — rejected at creation, never quietly kept.
COMPUTABLE_RULES = {
    "starting_balance", "allowed_instruments", "daily_loss_pct",
    "max_drawdown_pct", "entry_cap",
}
TIE_BREAK = "highest equity, then lowest max drawdown, then earliest final trade"


def validate_ruleset(ruleset: dict[str, Any]) -> list[str]:
    """A rule the platform cannot enforce is never used for a serious
    competition: unknown keys are rejected with their names."""
    errors = []
    for key in ruleset:
        if key not in COMPUTABLE_RULES:
            errors.append(
                f"{key!r} is unverifiable — the platform cannot enforce it "
                "(§54.3); only computable rules are allowed")
    balance = float(ruleset.get("starting_balance", 0) or 0)
    if balance <= 0:
        errors.append("starting_balance must be positive")
    for pct_key in ("daily_loss_pct", "max_drawdown_pct"):
        value = ruleset.get(pct_key)
        if value is not None and not 0 < float(value) < 100:
            errors.append(f"{pct_key} must be between 0 and 100")
    return errors


def _units_per_lot(db: Session, symbol: str) -> float:
    instrument = db.scalars(select(Instrument).where(
        Instrument.symbol == symbol, Instrument.delisted.is_(False))).first()
    units = float(instrument.units_per_lot) if instrument is not None else 0.0
    return units if units > 0 else 100_000.0


def _equity_path(db: Session, account: Account, starting: float
                 ) -> tuple[float, float, dict[str, float]]:
    """The account's equity path from its own record: FIFO disposals in
    order (realized, per-day) plus open legs marked at the last close.
    Returns (equity, max_drawdown_pct, day_pnls) — computed, never
    asserted, the same FIFO every tax lot uses (§39's engine, reused)."""
    report = fifo_tax_report(db, account.user_id, account.id)
    # the FIFO report matches LOTS (gains in price-units per lot); currency
    # needs the instrument's contract size — the same §39 engine, scaled
    realized_currency = sum(
        d.gain * _units_per_lot(db, d.instrument) for d in report.disposals)
    running = starting + realized_currency
    peak = starting
    max_dd = 0.0
    day_pnls: dict[str, float] = {}
    for disposal in report.disposals:
        day = disposal.closed_at[:10]
        day_pnls[day] = day_pnls.get(day, 0.0) + disposal.gain * _units_per_lot(db, disposal.instrument)
    equity = running
    # the drawdown over the walked path
    walked = starting
    for disposal in report.disposals:
        walked += disposal.gain * _units_per_lot(db, disposal.instrument)
        peak = max(peak, walked)
        if peak > 0:
            max_dd = max(max_dd, (peak - walked) / peak)
    positions = db.scalars(select(Position).where(
        Position.account_id == account.id, Position.status == "open")).all()
    for p in positions:
        instrument = db.scalars(select(Instrument).where(
            Instrument.symbol == p.instrument, Instrument.delisted.is_(False))).first()
        if instrument is None:
            continue
        bar = db.scalars(select(Bar).where(Bar.instrument_id == instrument.id)
                         .order_by(Bar.bar_ts.desc()).limit(1)).first()
        if bar is None:
            continue
        units = float(instrument.units_per_lot or 100_000.0)
        equity += ((bar.close - (p.avg_price or 0.0)) * (1 if p.qty > 0 else -1)
                   * abs(p.qty) * units)
    return round(equity, 2), round(max_dd * 100, 4), day_pnls


class CompetitionEngine:
    def __init__(self, runtime=None) -> None:  # runtime reserved for future fan-out
        self.runtime = runtime

    # -- lifecycle -----------------------------------------------------------

    def create(self, db: Session, user_id: int, name: str, ruleset: dict[str, Any],
               ends_at: datetime) -> Competition:
        errors = validate_ruleset(ruleset)
        if errors:
            raise ValueError("; ".join(errors))
        ruleset = {**ruleset, "tie_break": TIE_BREAK}   # displayed, not a surprise
        row = Competition(name=name, ruleset=ruleset, ends_at=ends_at,
                          created_by=user_id, state="open")
        db.add(row)
        db.commit()
        return row

    def enter(self, db: Session, competition: Competition, user_id: int) -> CompetitionEntry:
        """Entry provisions the entrant's account: a paper account whose
        rails ARE the ruleset — the daily-loss rail stops the breach, the
        allowlist bounds the instruments."""
        from datetime import timezone as _tz

        ends_at = competition.ends_at
        if ends_at.tzinfo is None:      # SQLite round-trips can drop the zone
            ends_at = ends_at.replace(tzinfo=_tz.utc)
        if competition.state != "open" or utcnow() > ends_at:
            raise ValueError("the entry window is closed")
        cap = int(competition.ruleset.get("entry_cap", 0) or 0)
        if cap:
            entered = db.query(CompetitionEntry).filter_by(
                competition_id=competition.id).count()
            if entered >= cap:
                raise ValueError("the entry cap is reached")

        venue = db.scalars(select(Venue).where(Venue.slug == "paper")).first()
        if venue is None:  # pragma: no cover - the paper venue always exists
            venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                          paper_default=True)
            db.add(venue)
            db.flush()
        ruleset = competition.ruleset
        account = Account(
            user_id=user_id, venue_id=venue.id,
            label=f"comp:{competition.name}", environment="paper",
            balance=float(ruleset.get("starting_balance", 10_000)),
            equity=float(ruleset.get("starting_balance", 10_000)),
            api_enabled=True,
            rails={"allowlist": list(ruleset.get("allowed_instruments") or []),
                   "max_open_positions": 5,
                   "daily_loss_limit": float(ruleset.get("daily_loss_pct", 5)) / 100.0,
                   "max_orders_per_day": 200})
        db.add(account)
        db.flush()
        entry = CompetitionEntry(competition_id=competition.id, user_id=user_id,
                                  account_id=account.id)
        db.add(entry)
        db.commit()
        return entry

    # -- standings + freeze ----------------------------------------------------

    def _account_equity(self, db: Session, account: Account,
                        starting_balance: float) -> tuple[float, float]:
        """Equity from the account's own record: realized gains (FIFO over
        fills) + open positions marked at the last close in the record —
        computed, never asserted. Returns (equity, max_drawdown_pct)."""
        equity, max_dd_pct, _ = _equity_path(db, account, starting_balance)
        return equity, max_dd_pct

    def standings(self, db: Session, competition: Competition) -> list[dict[str, Any]]:
        """Live standings, ordered by the displayed tie-break."""
        starting = float(competition.ruleset.get("starting_balance", 10_000))
        rows = []
        for entry in db.scalars(select(CompetitionEntry).where(
                CompetitionEntry.competition_id == competition.id)).all():
            account = db.get(Account, entry.account_id)
            equity, max_dd = self._account_equity(db, account, starting)
            last_fill = db.scalars(select(Fill).join(Order).where(
                Order.account_id == account.id).order_by(Fill.id.desc()).limit(1)).first()
            rows.append({"entry_id": entry.id, "user_id": entry.user_id,
                         "equity": equity, "max_drawdown_pct": max_dd,
                         "final_trade_ts": (last_fill.filled_at.isoformat()
                                            if last_fill else None)})
        rows.sort(key=lambda r: (-r["equity"], r["max_drawdown_pct"],
                                 r["final_trade_ts"] or "9999"))
        return rows

    def close(self, db: Session, competition: Competition) -> dict[str, Any]:
        """Freeze: the standings compute from the frozen accounts, the
        winners' summaries publish as paper-marked certificates."""
        competition.state = "closed"
        standings = self.standings(db, competition)
        competition.standings = standings
        db.commit()
        from .certificates import build_certificate

        winner_certs = []
        if standings:
            top = standings[0]
            winner_certs.append(build_certificate(
                user_id=top["user_id"], account_id=None,
                record_days=0, max_drawdown_pct=top["max_drawdown_pct"],
                daily_loss_days=0, slippage_pct_of_spread=0.0, total_trades=0,
                win_rate_pct=0.0, truth_label="simulated",
                note=f"competition win: {competition.name} (paper-marked, §54.3)"))
        return {"competition_id": competition.id, "standings": standings,
                "tie_break": TIE_BREAK, "winner_certificates": winner_certs}


# -- §54.4: the prop-firm-sim challenges ----------------------------------------

SHIPPED_PROFILES = [
    {"name": "Standard 50K", "rules": {
        "starting_balance": 50_000.0, "profit_target_pct": 10.0,
        "daily_loss_pct": 5.0, "max_drawdown_pct": 10.0,
        "min_days": 5, "consistency_pct": 40.0}},
    {"name": "Swift 25K", "rules": {
        "starting_balance": 25_000.0, "profit_target_pct": 8.0,
        "daily_loss_pct": 4.0, "max_drawdown_pct": 8.0,
        "min_days": 3, "consistency_pct": 0.0}},   # no consistency rule
]


class ChallengeEngine:
    def __init__(self) -> None:
        pass

    def ensure_shipped_profiles(self, db: Session) -> None:
        for profile in SHIPPED_PROFILES:
            existing = db.scalars(select(FirmProfile).where(
                FirmProfile.name == profile["name"],
                FirmProfile.shipped.is_(True))).first()
            if existing is None:
                db.add(FirmProfile(name=profile["name"], rules=profile["rules"],
                                   shipped=True))
        db.commit()

    def start(self, db: Session, user_id: int, profile: FirmProfile,
              starting_balance: float | None = None) -> Challenge:
        """Provision the challenge: a paper account with the profile's
        rails (the daily-loss rail halts entries at the limit), the
        challenge evaluates the rest from the account's own fills."""
        venue = db.scalars(select(Venue).where(Venue.slug == "paper")).first()
        balance = float(starting_balance
                       or profile.rules.get("starting_balance", 50_000.0))
        account = Account(
            user_id=user_id, venue_id=venue.id,
            label=f"challenge:{profile.name}", environment="paper",
            balance=balance, equity=balance, api_enabled=True,
            rails={"allowlist": [], "max_open_positions": 5,
                   "daily_loss_limit": float(profile.rules.get("daily_loss_pct", 5)) / 100.0,
                   "max_orders_per_day": 200})
        db.add(account)
        db.flush()
        challenge = Challenge(user_id=user_id, profile_id=profile.id,
                              account_id=account.id,
                              rules={**profile.rules, "starting_balance": balance})
        db.add(challenge)
        db.commit()
        return challenge

    def gauges(self, db: Session, challenge: Challenge) -> dict[str, Any]:
        """The tracker's gauges, computed from fills — the same numbers a
        real tracker would show, labeled simulated (§54.4)."""
        rules = challenge.rules
        starting = float(rules.get("starting_balance", 50_000))
        account = db.get(Account, challenge.account_id)
        equity, max_dd_pct, day_pnls = _equity_path(db, account, starting)
        max_dd = max_dd_pct / 100.0
        days_traded = len(day_pnls)
        total_profit = max(0.0, equity - starting)
        best_day = max(day_pnls.values()) if day_pnls else 0.0
        consistency_used = (best_day / total_profit * 100) if total_profit > 0 else 0.0
        return {
            "truth_label": "simulated",          # a sim gauge says so, always
            "equity": round(equity, 2),
            "profit_pct": round((equity - starting) / starting * 100, 3),
            "target_pct": float(rules.get("profit_target_pct", 10)),
            "max_drawdown_pct": round(max_dd * 100, 3),
            "drawdown_limit_pct": float(rules.get("max_drawdown_pct", 10)),
            "daily_loss_pct": float(rules.get("daily_loss_pct", 5)),
            "days_traded": days_traded,
            "min_days": int(rules.get("min_days", 1)),
            "consistency_used_pct": round(consistency_used, 2),
            "consistency_limit_pct": float(rules.get("consistency_pct", 0)),
        }

    def evaluate(self, db: Session, challenge: Challenge) -> dict[str, Any]:
        """The verdict at the profile's own criteria — pass, fail, or
        still running, with the reason stated."""
        gauges = self.gauges(db, challenge)
        rules = challenge.rules
        verdict = "running"
        reason = None
        if gauges["max_drawdown_pct"] >= gauges["drawdown_limit_pct"]:
            verdict = "failed"
            reason = (f"max drawdown {gauges['max_drawdown_pct']:.2f}% reached the "
                      f"{gauges['drawdown_limit_pct']:.1f}% limit")
        elif gauges["profit_pct"] >= gauges["target_pct"]:
            if gauges["days_traded"] < gauges["min_days"]:
                verdict = "running"
                reason = (f"target reached, but min_days "
                          f"({gauges['min_days']}) not yet traded "
                          f"({gauges['days_traded']})")
            elif (gauges["consistency_limit_pct"] > 0
                  and gauges["consistency_used_pct"] > gauges["consistency_limit_pct"]):
                verdict = "running"
                reason = (f"consistency rule: the best day is "
                          f"{gauges['consistency_used_pct']:.1f}% of total profit, "
                          f"over the {gauges['consistency_limit_pct']:.0f}% limit")
            else:
                verdict = "passed"
                reason = (f"profit target {gauges['target_pct']:.1f}% reached over "
                          f"{gauges['days_traded']} days")
        challenge.state = verdict
        challenge.gauges = gauges
        challenge.verdict_reason = reason
        if verdict != "running":
            from ..models.identity import utcnow as _u
            challenge.closed_at = _u()
        db.commit()
        return {"state": verdict, "reason": reason, "gauges": gauges}
