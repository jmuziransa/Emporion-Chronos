"""Demo seed — fresh-database bootstrap so the platform is usable immediately.

Creates (only when the DB has no users):
  * demo user  demo@emporion.local / demo1234  (role admin — full UI access)
  * 4 paper accounts: Group Leader (10k), Prop Follower (5k), Swing Follower
    (20k), Scalper (3k)
  * one active copier (lot_multiplier 100%) with equity protection
  * an account GROUP with a leader — demonstrating follow-the-leader: the
    group auto-maintains its own copier (master = leader)
  * one paused demo strategy hooked to the leader account
  * a couple of historical closed trades on the master for analytics

Set EMPORION_SEED_DEMO=0 to disable.
"""
from __future__ import annotations

from .brokers.paper import paper_price  # noqa: F401 — available for future seeds
from .config import settings
from .database import Database
from .events import EventBus
from .security import hash_password
from .services import accounts as accounts_svc
from .services import copiers as copiers_svc
from .services import groups as groups_svc
from .services import trading

DEMO_EMAIL = "demo@emporion.local"
DEMO_PASSWORD = "demo1234"


async def seed_if_fresh(db: Database, bus: EventBus, brokers: dict) -> bool:
    if not settings.seed_demo:
        return False
    if db.one("SELECT 1 FROM users LIMIT 1"):
        return False

    from .database import new_id, now

    uid = new_id()
    db.execute(
        "INSERT INTO users(id,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
        (uid, DEMO_EMAIL, hash_password(DEMO_PASSWORD), "admin", now()),
    )
    bus.emit(uid, "user.registered", {"email": DEMO_EMAIL, "role": "admin", "seed": True})

    leader = None
    followers = []
    try:
        leader = await _bind(db, bus, brokers, uid, "paper", "Group Leader (paper)",
                             {"starting_balance": 10_000})
        followers.append(await _bind(db, bus, brokers, uid, "paper", "Prop Follower (paper)",
                                     {"starting_balance": 5_000}))
        followers.append(await _bind(db, bus, brokers, uid, "paper", "Swing Follower (paper)",
                                     {"starting_balance": 20_000}))
        extra = await _bind(db, bus, brokers, uid, "paper", "Scalper (paper)",
                            {"starting_balance": 3_000})
    except Exception:  # noqa: BLE001 — seeding must never crash startup
        return False

    # classic copier (leader -> the two followers)
    copiers_svc.create_copier(db, bus, uid, {
        "name": "Main Copier — 1:1 mirror",
        "master_account_id": leader["id"],
        "risk_type": "lot_multiplier",
        "risk_params": {"multiplier": 1.0},
        "followers": [{"account_id": f["id"]} for f in followers],
        "copy_sl": True, "copy_tp": True,
        "symbol_filter": {"mode": "all", "list": []},
        "trading_hours": [],
        "equity_guard": {"enabled": True, "min_equity": 4000, "max_daily_loss_pct": 10,
                          "action": "close_all_and_pause"},
        "start_active": True,
    })

    # follow-the-leader group: leader + members; auto-syncs its own copier
    try:
        group = groups_svc.create_group(
            db, uid, "Alpha Desk", "Leader trades, everyone follows (auto copier)",
            leader_account_id=leader["id"])
        groups_svc.add_member(db, uid, group["id"], followers[0]["id"])
        groups_svc.add_member(db, uid, group["id"], followers[1]["id"])
        groups_svc.add_member(db, uid, group["id"], extra["id"])
        # activate the group copier with a 50% size policy
        g = db.one("SELECT id FROM copiers WHERE group_id=?", (group["id"],))
        if g:
            db.execute(
                "UPDATE copiers SET status='active', risk_type='lot_multiplier',"
                " risk_params='{\"multiplier\":0.5}', updated_at=? WHERE id=?",
                (now(), g["id"]))
    except Exception:  # noqa: BLE001
        pass

    # demo strategy hooked to the leader (paused — one click to start)
    try:
        sid = new_id()
        db.execute(
            "INSERT INTO strategies(id,user_id,name,description,account_id,group_id,symbols,"
            "rules,risk,execution,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, uid, "EURUSD Momentum", "MA(9/21) cross on EURUSD, trades the leader account",
             leader["id"],
             db.one("SELECT id FROM account_groups WHERE user_id=? LIMIT 1", (uid,))["id"],
             db.j(["EURUSD"]),
             db.j({"entry": {"kind": "ma_cross", "fast": 9, "slow": 21},
                   "exit": {"kind": "ma_cross", "fast": 21, "slow": 9},
                   "cooldown_sec": 1800}),
             db.j({"lot": 0.1, "sl_pips": 20}),
             db.j({"mode": "market", "trailing": {"trail_start_pips": 15, "distance_pips": 10,
                                                  "step_pips": 2}}),
             "paused", now(), now()),
        )
    except Exception:  # noqa: BLE001
        pass

    await _seed_history(db, bus, brokers, uid, leader["id"])
    await _seed_v3(db, bus, uid)
    return True


async def _bind(db, bus, brokers, uid, platform, label, creds):
    """await bind_account — returns the inserted row."""
    row = await accounts_svc.bind_account(db, bus, brokers, uid, platform, label, creds)
    return row


async def _seed_history(db, bus, brokers, uid, master_id) -> None:
    """Two closed round-trips on the master so analytics has data."""
    async def _place_and_close(symbol, side, volume, coid):
        res = await trading.place_order(
            db, bus, brokers, uid, master_id, symbol=symbol, side=side,
            volume=volume, order_type="market", client_order_id=coid,
        )
        pos = res.get("position")
        if pos:
            await trading.close_position(db, bus, brokers, uid, pos["id"])

    await _place_and_close("EURUSD", "buy", 0.5, "seed-eurusd-buy")
    await _place_and_close("XAUUSD", "sell", 0.1, "seed-xauusd-sell")


# ═════════════════════════════════════════════════════════════════════════════
# v3 seed — universal-platform demo content (migration 003 tables).
# Every block is guarded (SELECT before INSERT) and wrapped so a partial
# failure can never break startup.
# ═════════════════════════════════════════════════════════════════════════════

# plan specs mirror app/engines/billing/service.py PLAN_SPECS (all $0 beta)
_BILLING_PLANS = [
    {"code": "free", "name": "Free", "price_monthly": 0.0,
     "limits": {"max_accounts": 3, "max_copiers": 2, "max_strategies": 5,
                "api_rpm": 60}},
    {"code": "pro", "name": "Pro (beta)", "price_monthly": 0.0,
     "limits": {"max_accounts": 25, "max_copiers": 20, "max_strategies": 50,
                "api_rpm": 600}},
    {"code": "enterprise", "name": "Enterprise (beta)", "price_monthly": 0.0,
     "limits": {"max_accounts": 100, "max_copiers": 100, "max_strategies": 500,
                "api_rpm": 6000}},
]

# builder DSL (lab engine builder.py contract: rules / exit_rules)
_MEAN_REVERSION_CONFIG = {
    "rules": [
        {"if": {"left": "rsi_14", "op": "<", "right": 30},
         "then": {"action": "buy", "size_pct": 2.0}},
    ],
    "exit_rules": [
        {"if": {"left": "rsi_14", "op": ">", "right": 60},
         "then": {"action": "close"}},
    ],
    "risk": {"sl_atr": 2.0, "tp_atr": 3.0},
}

# plausible completed-backtest artifacts (engine metric key names)
_BT_METRICS = {
    "total_return_pct": 18.42, "cagr": 0.1842, "sharpe": 1.42, "sortino": 1.87,
    "max_drawdown_pct": 6.31, "calmar": 2.92, "profit_factor": 1.61,
    "win_rate": 0.583, "expectancy": 0.0091, "exposure_pct": 34.7,
    "trades_count": 12, "avg_trade_pct": 1.53, "best_trade_pct": 4.12,
    "worst_trade_pct": -1.44, "recovery_factor": 2.92,
}
_BT_ROBUSTNESS = {
    "monte_carlo": {"p5": 6.8, "p50": 17.9, "p95": 31.4, "runs": 1000},
    "walk_forward": [
        {"segment": 1, "is_return": 0.091, "oos_return": 0.072},
        {"segment": 2, "is_return": 0.114, "oos_return": 0.061},
        {"segment": 3, "is_return": 0.102, "oos_return": 0.088},
    ],
    "overfit_score": 0.31,
}

_QUANT_RESULT = {
    "ok": True,
    "symbol": "EURUSD",
    "ic": {"momentum_6": 0.041, "mean_reversion_zscore_5": -0.057,
           "volatility_20": 0.019},
    "t_stats": {"momentum_6": 2.14, "mean_reversion_zscore_5": -2.71,
                "volatility_20": 0.93},
    "factor_returns": {"momentum_6": 0.0032, "mean_reversion_zscore_5": 0.0048,
                       "volatility_20": -0.0011},
}

_MKT_STATS_STRATEGY = {"win_rate": 0.62, "sharpe": 1.31, "sortino": 1.68,
                       "max_dd": 0.087, "roi": 0.214, "months": 6,
                       "profit_factor": 1.55, "revenue": 0.0}
_MKT_STATS_COPIER = {"win_rate": 0.57, "sharpe": 1.04, "sortino": 1.29,
                     "max_dd": 0.112, "roi": 0.148, "months": 4,
                     "profit_factor": 1.38, "revenue": 0.0}

_AI_VERDICT = {"stance": "bullish", "confidence": 0.62,
               "thesis": "Momentum + sentiment tilt higher; risk agent "
                         "approved with size caps.",
               "votes": {"bullish": 3, "bearish": 1, "neutral": 1}}
_AI_ROUNDS = [
    [{"agent": "fundamental", "stance": "neutral", "confidence": 0.44,
      "thesis": "Rate path flat; carry favours EUR dips being bought.",
      "key_points": ["range regime", "no policy surprise priced"]},
     {"agent": "technical", "stance": "bullish", "confidence": 0.66,
      "thesis": "Higher lows on 1h; RSI reset above 40.",
      "key_points": ["trend structure intact", "volume confirms"]},
     {"agent": "sentiment", "stance": "bullish", "confidence": 0.58,
      "thesis": "Fear&greed mid-range; news lexicon tilts positive.",
      "key_points": ["positioning not crowded"]},
     {"agent": "quant", "stance": "bullish", "confidence": 0.61,
      "thesis": "Momentum factor IC positive; mean-reversion z-score low.",
      "key_points": ["6-bar momentum IC 0.041"]},
     {"agent": "risk", "stance": "neutral", "confidence": 0.5,
      "thesis": "Size to 1% risk; daily drawdown headroom fine.",
      "key_points": ["guardrails active"]}],
    [{"agent": "fundamental", "stance": "neutral", "confidence": 0.46,
      "thesis": "Unchanged after round-1 debate.",
      "key_points": []},
     {"agent": "risk", "stance": "neutral", "confidence": 0.52,
      "thesis": "Approve bullish verdict with half size.",
      "key_points": ["cap daily trades"]}],
]


def _equity_curve_points(n: int = 50, start: float = 100_000.0,
                          end: float = 118_420.0) -> list[dict]:
    """Smooth ascending equity curve with a mid-run drawdown."""
    import math
    pts = []
    for i in range(n):
        t = i / (n - 1)
        wave = -0.035 * math.exp(-((t - 0.55) ** 2) / 0.02)   # dip near 55%
        value = start + (end - start) * (t + wave * (1 if t > 0.5 else 0.4))
        ts_offset = (n - 1 - i) * 3600
        pts.append({"i": i, "ts": ts_offset, "equity": round(value, 2)})
    return pts


def _bt_trades(n: int = 12) -> list[dict]:
    """12 plausible round-trips on EURUSD around 1.085."""
    out = []
    price = 1.0810
    for i in range(n):
        entry = round(price + i * 0.0042, 5)
        win = i % 12 in (0, 1, 3, 4, 6, 8, 9)          # 7/12 winners
        move = 0.0058 if win else -0.0031
        exit_ = round(entry + move, 5)
        out.append({
            "i": i + 1, "symbol": "EURUSD", "side": "buy",
            "size": 0.5, "entry_price": entry, "exit_price": exit_,
            "pnl": round((exit_ - entry) * 50_000.0, 2),
            "bars": 14, "ts_entry": (12 - i) * 86400,
            "ts_exit": (12 - i) * 86400 + 50400,
        })
    return out


async def _seed_v3(db, bus, uid) -> None:
    """v3 demo content — lab, backtest, quant, marketplace, notifications,
    billing, automation, AI committee (all guarded + idempotent)."""
    from hashlib import sha256

    from .database import new_id, now

    # ── 1. lab strategies: builder (active) + webhook (secret hashed) ──────
    builder_id = None
    try:
        if not db.one("SELECT 1 FROM lab_strategies WHERE user_id=? LIMIT 1", (uid,)):
            builder_id = new_id()
            db.execute(
                "INSERT INTO lab_strategies(id,user_id,name,kind,language,config,"
                "code,status,paper_account_id,symbol,timeframe,last_run_at,"
                "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (builder_id, uid, "EURUSD Mean Reversion (demo)", "builder",
                 "python", db.j(_MEAN_REVERSION_CONFIG), None, "active", None,
                 "EURUSD", "1h", None, now(), now()),
            )
            secret_hash = sha256(b"demo-secret").hexdigest()
            db.execute(
                "INSERT INTO lab_strategies(id,user_id,name,kind,language,config,"
                "code,status,paper_account_id,symbol,timeframe,last_run_at,"
                "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_id(), uid, "TradingView Alerts (demo)", "webhook", "python",
                 db.j({"secret_hash": secret_hash, "symbol_default": "EURUSD"}),
                 None, "active", None, "EURUSD", "1h", None, now(), now()),
            )
    except Exception:  # noqa: BLE001
        pass

    # ── 2. one completed backtest on the builder strategy (EURUSD 1h) ──────
    try:
        if not db.one("SELECT 1 FROM backtests WHERE user_id=? LIMIT 1", (uid,)):
            db.execute(
                "INSERT INTO backtests(id,user_id,name,strategy_ref,symbol,timeframe,"
                "start_ts,end_ts,config,status,progress,metrics,equity_curve,trades,"
                "robustness,log,created_at,finished_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_id(), uid, "EURUSD Mean Reversion — 1h baseline",
                 db.j({"kind": "lab", "id": builder_id, "params": {}}),
                 "EURUSD", "1h", None, None,
                 db.j({"engine": "event_driven", "capital": 100_000.0,
                       "spread_bps": 1.0, "commission_bps": 0.0,
                       "slippage_bps": 1.0}),
                 "done", 1.0, db.j(_BT_METRICS),
                 db.j(_equity_curve_points()), db.j(_bt_trades()),
                 db.j(_BT_ROBUSTNESS),
                 "seeded demo run — deterministic synthetic candles",
                 now(), now()),
            )
    except Exception:  # noqa: BLE001
        pass

    # ── 3. one completed factors quant job ──────────────────────────────────
    try:
        if not db.one("SELECT 1 FROM quant_jobs WHERE user_id=? LIMIT 1", (uid,)):
            db.execute(
                "INSERT INTO quant_jobs(id,user_id,kind,params,status,result,"
                "created_at,finished_at) VALUES(?,?,?,?,?,?,?,?)",
                (new_id(), uid, "factors",
                 db.j({"symbol": "EURUSD", "timeframe": "1h",
                       "factors": ["momentum_6", "mean_reversion_zscore_5",
                                   "volatility_20"]}),
                 "done", db.j(_QUANT_RESULT), now(), now()),
            )
    except Exception:  # noqa: BLE001
        pass

    # ── 4. marketplace: 2 verified strategies + 1 copier, demo subscribed ──
    subscribed_listing = None
    try:
        if not db.one("SELECT 1 FROM marketplace_listings WHERE seller_id=? LIMIT 1",
                      (uid,)):
            for title, kind, stats in (
                ("Alpha Momentum EURUSD", "strategy", _MKT_STATS_STRATEGY),
                ("Gold Swing Signals", "strategy", _MKT_STATS_STRATEGY),
                ("Steady Copier — 0.5x risk", "copier", _MKT_STATS_COPIER),
            ):
                lid = new_id()
                verified = 1 if kind == "strategy" else 0
                db.execute(
                    "INSERT INTO marketplace_listings(id,seller_id,title,description,"
                    "kind,ref_id,price_monthly,verified,stats,active,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (lid, uid, title,
                     f"Demo {kind} listing — verified track record (beta, $0).",
                     kind, None, 0.0, verified, db.j(stats), 1, now()),
                )
                if subscribed_listing is None:
                    subscribed_listing = lid
        if subscribed_listing is None:
            row = db.one("SELECT id FROM marketplace_listings WHERE seller_id=? "
                         "LIMIT 1", (uid,))
            subscribed_listing = row["id"] if row else None
        if subscribed_listing and not db.one(
                "SELECT 1 FROM marketplace_subs WHERE user_id=? LIMIT 1", (uid,)):
            db.execute(
                "INSERT INTO marketplace_subs(id,listing_id,user_id,status,fee_paid,"
                "started_at,created_at) VALUES(?,?,?,'active',0,?,?)",
                (new_id(), subscribed_listing, uid, now(), now()),
            )
    except Exception:  # noqa: BLE001
        pass

    # ── 5. notification channels (email/telegram/discord, empty configs) ───
    try:
        for kind, label in (("email", "Email (not configured)"),
                            ("telegram", "Telegram (not configured)"),
                            ("discord", "Discord (not configured)")):
            if not db.one("SELECT 1 FROM notification_channels WHERE user_id=? "
                          "AND kind=?", (uid, kind)):
                db.execute(
                    "INSERT INTO notification_channels(id,user_id,kind,label,config,"
                    "enabled,created_at) VALUES(?,?,?,?,?,1,?)",
                    (new_id(), uid, kind, label, "{}", now()),
                )
    except Exception:  # noqa: BLE001
        pass

    # ── 6. billing: plans + demo on pro (all $0 beta) ──────────────────────
    try:
        for spec in _BILLING_PLANS:
            if not db.one("SELECT 1 FROM billing_plans WHERE code=?", (spec["code"],)):
                db.execute(
                    "INSERT INTO billing_plans(id,code,name,price_monthly,limits,"
                    "active,created_at) VALUES(?,?,?,?,?,1,?)",
                    (new_id(), spec["code"], spec["name"], spec["price_monthly"],
                     db.j(spec["limits"]), now()),
                )
        if not db.one("SELECT 1 FROM billing_subscriptions WHERE user_id=?", (uid,)):
            pro = db.one("SELECT id FROM billing_plans WHERE code='pro'")
            if pro:
                db.execute(
                    "INSERT INTO billing_subscriptions(id,user_id,plan_id,status,"
                    "started_at,renewed_at) VALUES(?,?,?,'active',?,?)",
                    (new_id(), uid, pro["id"], now(), now()),
                )
    except Exception:  # noqa: BLE001
        pass

    # ── 7. one automation rule: daily drawdown guard ───────────────────────
    try:
        if not db.one("SELECT 1 FROM automation_rules WHERE user_id=? LIMIT 1", (uid,)):
            db.execute(
                "INSERT INTO automation_rules(id,user_id,name,trigger,actions,"
                "cooldown_sec,enabled,last_run,created_at)"
                " VALUES(?,?,?,?,?,300,1,NULL,?)",
                (new_id(), uid, "Daily drawdown guard (demo)",
                 db.j({"metric": "daily_drawdown_pct", "op": ">", "value": 5}),
                 db.j([{"type": "close_all"},
                       {"type": "notify",
                        "subject": "Drawdown limit hit",
                        "body": "Daily drawdown exceeded 5% — all positions "
                                "closed and copiers paused."}]),
                 now()),
            )
    except Exception:  # noqa: BLE001
        pass

    # ── 8. one AI committee run ─────────────────────────────────────────────
    try:
        if not db.one("SELECT 1 FROM ai_committee_runs WHERE user_id=? LIMIT 1", (uid,)):
            db.execute(
                "INSERT INTO ai_committee_runs(id,user_id,topic,context,verdict,"
                "rounds,created_at) VALUES(?,?,?,?,?,?,?)",
                (new_id(), uid, "EURUSD week outlook",
                 db.j({"symbol": "EURUSD", "timeframe": "1h"}),
                 db.j(_AI_VERDICT), db.j(_AI_ROUNDS), now()),
            )
    except Exception:  # noqa: BLE001
        pass
